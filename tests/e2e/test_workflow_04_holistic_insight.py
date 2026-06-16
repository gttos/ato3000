import importlib
import pytest
import asyncio
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.db.models import WorkflowEventModel
from app.adapters.fake.fake_llm_gateway import FakeLLMGateway
from app.api.routes import get_llm_gateway
from app.main import app

prompts_module = importlib.import_module("app.workflows.04_holistic_insight.prompts")
AnalyzerOutput = prompts_module.AnalyzerOutput
HolisticInsightOutput = prompts_module.HolisticInsightOutput
InsightEvaluationOutput = prompts_module.InsightEvaluationOutput
RewrittenInsightOutput = prompts_module.RewrittenInsightOutput


# Mock statistics payload matching the new camelCase clusters schema
MOCK_NEW_PAYLOAD = {
    "meta": {
        "userHistoryDays": 2545.766077455,
        "totalCrushes": 179,
        "totalExperiences": 89,
        "totalRelationships": 286,
        "generatedAt": "2026-06-02T16:23:42+00:00"
    },
    "clusters": {
        "emotionalPulse": {
            "metrics": {
                "positiveEmotionEvolution": {"value": [{"period": "2025-03", "averageSatisfactionValue": 1}]},
                "satisfactionCurrentVsPast": {"value": {"difference": 0.4}},
                "emotionsOnFirstDates": {"value": {"totalFirstExperiences": 48}},
                "emotionsPerStage": {"value": {"byCrushStatus": [], "byRelationshipType": []}},
                "userExperienceProfile": {"value": {"slug": "mostly_positive", "title": "Energía positiva sostenida"}},
                "currentMomentum": {"value": {"crushTrend": "stable"}},
                "bestDaysForDates": {"value": []}
            }
        },
        "attractionDna": {
            "metrics": {
                "ratingProfileAll": {"value": {}},
                "topPhysicalTraits": {"value": []},
                "topAdjectiveTraits": {"value": []},
                "commonTraitsInWins": {"value": []},
                "userInsightProfile": {"value": {}}
            }
        },
        "conversionFunnel": {
            "metrics": {
                "winVsLostRatio": {"value": 0.45},
                "crushToDateRate": {"value": 0.3},
                "rejectionRate": {"value": 0.2}
            }
        },
        "bondingDynamics": {
            "metrics": {
                "commitmentLevel": {"value": []},
                "averageTimeInFlirt": {"value": 10.85}
            }
        },
        "personalEvolution": {
            "metrics": {
                "preferenceEvolution": {"value": []},
                "insightProfileEvolution": {"value": []}
            }
        }
    }
}


def setup_fake_gateway_happy() -> FakeLLMGateway:
    gateway = FakeLLMGateway()

    # Mock each cluster analysis response based on the prompt
    def mock_analyzer(prompt: str) -> AnalyzerOutput:
        if "emotionalPulse" in prompt:
            return AnalyzerOutput(insight_fragment="[Fragment: Emotional Pulse shows stable momentum and high satisfaction.]")
        elif "attractionDna" in prompt:
            return AnalyzerOutput(insight_fragment="[Fragment: Attraction DNA shows preference for Leo and Cáncer.]")
        elif "conversionFunnel" in prompt:
            return AnalyzerOutput(insight_fragment="[Fragment: Conversion Funnel shows steady win rate and low rejection.]")
        elif "bondingDynamics" in prompt:
            return AnalyzerOutput(insight_fragment="[Fragment: Bonding Dynamics indicates long times in flirt stage.]")
        elif "personalEvolution" in prompt:
            return AnalyzerOutput(insight_fragment="[Fragment: Personal Evolution shows transition to a more selective state.]")
        return AnalyzerOutput(insight_fragment="[Fragment: Generic Analysis.]")

    gateway.structured_responses[AnalyzerOutput] = mock_analyzer

    # Mock synthesize response
    gateway.mock_structured_output(
        HolisticInsightOutput,
        HolisticInsightOutput(
            full_report=(
                "## Resumen Holístico\n\n"
                "Tu pulso emocional se mantiene estable con buena energía en relaciones recientes. "
                "Parece que estás prefiriendo dinámicas más profundas con tiempos prolongados en etapas previas."
            )
        )
    )

    # Mock evaluation response
    gateway.mock_structured_output(
        InsightEvaluationOutput,
        InsightEvaluationOutput(passed=True, risk_level="low", errors=[], notes="Passed verification.")
    )

    return gateway


@pytest.mark.asyncio
async def test_holistic_insight_happy_path(
    test_client: AsyncClient, db_session: AsyncSession, testing_session_local
):
    fake_gateway = setup_fake_gateway_happy()
    app.dependency_overrides[get_llm_gateway] = lambda: fake_gateway

    payload = {
        "workflow_type": "holistic_insight",
        "input": {
            "raw_statistics": MOCK_NEW_PAYLOAD,
            "generation_options": {
                "language": "es",
                "tone": "reflective_formal"
            },
            "safety_options": {
                "avoid_diagnosis": True
            }
        }
    }

    response = await test_client.post("/workflow-runs", json=payload)
    assert response.status_code == 202
    data = response.json()
    run_id = data["run_id"]

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.05, session_maker=testing_session_local, llm_gateway=fake_gateway
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    # Verify run completed successfully
    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "completed", f"Run failed, errors: {data.get('errors')}"
    
    result = data["result"]
    assert "final_insight" in result
    assert "## Resumen Holístico" in result["final_insight"]
    assert "Tu pulso emocional" in result["final_insight"]

    # Verify audit events
    events_response = await test_client.get(f"/workflow-runs/{run_id}/events")
    events_data = events_response.json()["events"]
    nodes_executed = [e["node"] for e in events_data if e["node"] is not None]
    
    assert "analyze_emotional_pulse" in nodes_executed
    assert "analyze_attraction_dna" in nodes_executed
    assert "analyze_conversion_funnel" in nodes_executed
    assert "analyze_bonding_dynamics" in nodes_executed
    assert "analyze_personal_evolution" in nodes_executed
    assert "synthesize_report" in nodes_executed
    assert "validate_message" in nodes_executed


@pytest.mark.asyncio
async def test_holistic_insight_insufficient_data(
    test_client: AsyncClient, testing_session_local
):
    fake_gateway = setup_fake_gateway_happy()
    app.dependency_overrides[get_llm_gateway] = lambda: fake_gateway

    # Low totalCrushes in meta
    low_crushes_payload = {
        "meta": {
            "userHistoryDays": 10.0,
            "totalCrushes": 3,
            "totalExperiences": 1,
            "totalRelationships": 1,
            "generatedAt": "2026-06-02T16:23:42+00:00"
        },
        "clusters": {}
    }

    payload = {
        "workflow_type": "holistic_insight",
        "input": {
            "raw_statistics": low_crushes_payload,
            "generation_options": {"language": "es"}
        }
    }

    response = await test_client.post("/workflow-runs", json=payload)
    data = response.json()
    run_id = data["run_id"]

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.05, session_maker=testing_session_local, llm_gateway=fake_gateway
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "completed"
    assert "Todavía no hay suficientes datos" in data["result"]["final_insight"]


@pytest.mark.asyncio
async def test_holistic_insight_rewrite_loop_triggered(
    test_client: AsyncClient, testing_session_local
):
    gateway = FakeLLMGateway()

    # Setup normal analyzers
    def mock_analyzer(prompt: str) -> AnalyzerOutput:
        return AnalyzerOutput(insight_fragment="[Fragment: test]")
    gateway.structured_responses[AnalyzerOutput] = mock_analyzer

    # Synthesizer returns report containing forbidden word "tóxico"
    gateway.mock_structured_output(
        HolisticInsightOutput,
        HolisticInsightOutput(full_report="Este patrón demuestra que tienes un vínculo tóxico con tus crushes.")
    )

    # First evaluation will fail due to deterministic check (forbidden word "tóxico"),
    # but we also mock the evaluation schema to verify state changes when evaluators run
    validation_calls = 0
    def mock_evaluation(prompt: str) -> InsightEvaluationOutput:
        nonlocal validation_calls
        validation_calls += 1
        if "tóxico" in prompt:
            return InsightEvaluationOutput(passed=False, risk_level="medium", errors=["forbidden_phrase:tóxico"], notes="Found forbidden word.")
        return InsightEvaluationOutput(passed=True, risk_level="low", errors=[], notes="Rewrite was clean.")
    gateway.structured_responses[InsightEvaluationOutput] = mock_evaluation

    # Rewriter mocks clean response
    gateway.mock_structured_output(
        RewrittenInsightOutput,
        RewrittenInsightOutput(full_report="Tu historial muestra dinámicas complejas pero saludables en tus vínculos.")
    )

    app.dependency_overrides[get_llm_gateway] = lambda: gateway

    payload = {
        "workflow_type": "holistic_insight",
        "input": {
            "raw_statistics": MOCK_NEW_PAYLOAD,
            "generation_options": {"language": "es"}
        }
    }

    response = await test_client.post("/workflow-runs", json=payload)
    run_id = response.json()["run_id"]

    from app.workers.workflow_worker import WorkflowWorker

    worker = WorkflowWorker(
        poll_interval=0.05, session_maker=testing_session_local, llm_gateway=gateway
    )
    task = asyncio.create_task(worker.start())
    await asyncio.sleep(0.5)
    worker.stop()
    await task

    response = await test_client.get(f"/workflow-runs/{run_id}")
    data = response.json()
    assert data["status"] == "completed"
    # Report was successfully rewritten to remove forbidden phrase
    assert "tóxico" not in data["result"]["final_insight"]
    assert "dinámicas complejas pero saludables" in data["result"]["final_insight"]
