def test_app_imports_without_error():
    from app.main import app

    assert app is not None
    assert app.title == "Ato3000 Workflow API"
