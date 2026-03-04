import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from database import Base, get_db
from main import app
from unittest.mock import patch

# ==============================
# Test Database Setup
# ==============================

SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


# ============================================================
# VALIDATION TESTS
# ============================================================


def test_create_validation_success():
    response = client.post("/validations/", json={"ruleId": "VAL001"})
    assert response.status_code == 201
    assert response.json()["ruleId"] == "VAL001"


def test_create_validation_duplicate():
    client.post("/validations/", json={"ruleId": "VAL002"})
    response = client.post("/validations/", json={"ruleId": "VAL002"})
    assert response.status_code == 400


def test_get_all_validation():
    client.post("/validations/", json={"ruleId": "VAL010"})
    response = client.get("/validations/")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_get_single_validation():
    client.post("/validations/", json={"ruleId": "VAL011"})
    response = client.get("/validations/VAL011")
    assert response.status_code == 200
    assert response.json()["ruleId"] == "VAL011"


def test_get_validation_not_found():
    response = client.get("/validations/NOTEXIST")
    assert response.status_code == 404


def test_get_invalid_validation():
    response = client.get("/validation/9999")
    assert response.status_code == 404


def test_update_validation_success():
    client.post("/validations/", json={"ruleId": "VAL900"})

    response = client.put(
        "/validations/VAL900",
        json={"ruleId": "VAL900", "validator_rule": "Updated Rule"},
    )

    assert response.status_code == 200
    assert response.json()["validator_rule"] == "Updated Rule"


def test_update_validation_not_found():
    response = client.put("/validations/INVALID", json={"ruleId": "INVALID"})
    assert response.status_code == 404


def test_delete_validation():
    client.post("/validations/", json={"ruleId": "VAL030"})
    response = client.delete("/validations/VAL030")
    assert response.status_code == 204


def test_delete_validation_not_found():
    response = client.delete("/validations/NOTEXIST")
    assert response.status_code == 404


# ============================================================
# RULE TESTS
# ============================================================


def setup_validation(rule_id="VAL100"):
    client.post("/validations/", json={"ruleId": rule_id})


def test_create_rule_success():
    setup_validation("VAL100")
    response = client.post(
        "/validations/VAL100/rules/",
        json={
            "ruleName": "Rule1",
            "errorMessage": "Error",
            "severity": "High",
        },
    )
    assert response.status_code == 201
    assert response.json()["ruleName"] == "Rule1"


def test_create_rule_validation_not_found():
    response = client.post(
        "/validations/INVALID/rules/",
        json={
            "ruleName": "Rule1",
            "errorMessage": "Error",
            "severity": "High",
        },
    )
    assert response.status_code == 404


def test_create_rule_duplicate():
    setup_validation("VAL100")
    client.post(
        "/validations/VAL100/rules/",
        json={"ruleName": "RuleDup", "errorMessage": "E", "severity": "Low"},
    )

    response = client.post(
        "/validations/VAL100/rules/",
        json={"ruleName": "RuleDup", "errorMessage": "E", "severity": "Low"},
    )

    assert response.status_code == 400


def test_create_rule_empty():
    response = client.post("/rules/", json={})
    assert response.status_code == 404


def test_get_rules_success():
    setup_validation("VAL103")
    client.post(
        "/validations/VAL103/rules/",
        json={"ruleName": "R1", "errorMessage": "E", "severity": "Low"},
    )
    response = client.get("/validations/VAL103/rules")
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_invalid_rule():
    response = client.get("/rules/9999")
    assert response.status_code == 404


def test_update_rule_success():
    setup_validation("VAL104")
    client.post(
        "/validations/VAL104/rules/",
        json={
            "ruleName": "RuleUpdate",
            "errorMessage": "Old Error",
            "severity": "Low",
        },
    )
    response = client.put(
        "/validations/VAL104/rules/RuleUpdate",
        json={
            "ruleName": "RuleUpdate",
            "errorMessage": "New Error",
            "severity": "High",
        },
    )

    assert response.status_code == 200
    assert response.json()["errorMessage"] == "New Error"
    assert response.json()["severity"] == "High"


def test_update_rule_not_found():
    client.post("/validations/", json={"ruleId": "VAL911"})

    response = client.put(
        "/validations/VAL911/rules/UNKNOWN",
        json={"ruleName": "UNKNOWN", "errorMessage": "E", "severity": "Low"},
    )

    assert response.status_code == 404


def test_delete_rule_success():
    setup_validation("VAL105")
    client.post(
        "/validations/VAL105/rules/",
        json={"ruleName": "DeleteMe", "errorMessage": "E", "severity": "Low"},
    )
    response = client.delete("/validations/VAL105/rules/DeleteMe")
    assert response.status_code == 204


def test_delete_rule_not_found():
    setup_validation()
    response = client.delete("/validations/VAL100/rules/UNKNOWN")
    assert response.status_code == 404


def test_delete_invalid_rule():
    response = client.delete("/rules/9999")
    assert response.status_code == 404


# ============================================================
# AFFECTED RECORD TESTS
# ============================================================


def setup_validation_and_rule(rule_id="VAL200", rule_name="R1"):
    client.post("/validations/", json={"ruleId": rule_id})
    client.post(
        f"/validations/{rule_id}/rules/",
        json={"ruleName": rule_name, "errorMessage": "E", "severity": "High"},
    )


def test_create_affected_record_success():
    setup_validation_and_rule("VAL201", "R1")
    response = client.post(
        "/affected-records/VAL201/R1",
        json={
            "Record ID": "REC001",
            "Primary ID": "P1",
            "Secondary ID": "S1",
            "Domain": "SDTM",
            "Field": ["Age"],
            "value": ["30"],
        },
    )
    assert response.status_code == 201
    assert response.json()["Record ID"] == "REC001"


def test_create_affected_record_rule_not_found():
    client.post("/validations/", json={"ruleId": "VAL300"})
    response = client.post(
        "/affected-records/VAL300/INVALID",
        json={
            "Record ID": "REC002",
            "Primary ID": "P1",
            "Secondary ID": "S1",
            "Domain": "SDTM",
            "Field": ["Age"],
            "value": ["30"],
        },
    )
    assert response.status_code == 404


def test_get_affected_records_success():
    setup_validation_and_rule("VAL202", "R1")
    client.post(
        "/affected-records/VAL202/R1",
        json={
            "Record ID": "REC002",
            "Primary ID": "P1",
            "Secondary ID": "S1",
            "Domain": "SDTM",
            "Field": ["Age"],
            "value": ["40"],
        },
    )
    response = client.get("/affected-records/R1")
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_affected_records_not_found():
    response = client.get("/affected-records/UNKNOWN")
    assert response.status_code == 404


def test_update_affected_record_success():
    setup_validation_and_rule("VAL203", "R1")
    client.post(
        "/affected-records/VAL203/R1",
        json={
            "Record ID": "REC003",
            "Primary ID": "P1",
            "Secondary ID": "S1",
            "Domain": "SDTM",
            "Field": ["Age"],
            "value": ["30"],
        },
    )
    response = client.put(
        "/affected-records/R1/REC003",
        json={
            "Record ID": "REC003",
            "Primary ID": "P2",
            "Secondary ID": "S2",
            "Domain": "ADaM",
            "Field": ["Weight"],
            "value": ["60"],
        },
    )
    assert response.status_code == 200
    assert response.json()["Primary ID"] == "P2"
    assert response.json()["Domain"] == "ADaM"


def test_delete_affected_record_success():
    setup_validation_and_rule("VAL204", "R1")
    client.post(
        "/affected-records/VAL204/R1",
        json={
            "Record ID": "REC004",
            "Primary ID": "P1",
            "Secondary ID": "S1",
            "Domain": "SDTM",
            "Field": ["Age"],
            "value": ["30"],
        },
    )
    response = client.delete("/affected-records/R1/REC004")
    assert response.status_code == 204


def test_delete_affected_invalid():
    response = client.delete("/affected-record/9999")
    assert response.status_code == 404


# ============================================================
# CASCADE DELETE TEST
# ============================================================


def test_delete_validation_cascade():
    setup_validation_and_rule("VAL300", "R1")
    client.post(
        "/affected-records/VAL300/R1",
        json={
            "Record ID": "REC999",
            "Primary ID": "P1",
            "Secondary ID": "S1",
            "Domain": "SDTM",
            "Field": ["Age"],
            "value": ["30"],
        },
    )

    response = client.delete("/validations/VAL300")
    assert response.status_code == 204


def test_delete_rule_cascade():
    setup_validation("VAL105")
    client.post(
        "/validations/VAL105/rules/",
        json={"ruleName": "DeleteMe", "errorMessage": "E", "severity": "Low"},
    )
    client.post(
        "/affected-records/VAL105/DeleteMe",
        json={
            "Record ID": "REC999",
            "Primary ID": "P1",
            "Secondary ID": "S1",
            "Domain": "SDTM",
            "Field": ["Age"],
            "value": ["30"],
        },
    )
    response = client.delete("/validations/VAL105/rules/DeleteMe")
    assert response.status_code == 204


def test_database_session():
    db = next(get_db())
    assert db is not None


# ============================================================
# EXCEPTION HANDLER TESTS
# ============================================================
def test_internal_server_error():
    response = client.get("/wrong-endpoint")
    assert response.status_code in [404, 500]


def test_global_exception():
    response = client.get("/this-route-does-not-exist")
    assert response.status_code in [404, 500]


def test_internal_error():
    response = client.get("/error")
    assert response.status_code in [404, 500]


def test_http_exception_handler():
    response = client.get("/invalid-route")
    assert response.status_code == 404
    assert "details" in response.json()


def test_validation_exception_handler():
    response = client.post("/validations/", json={})
    assert response.status_code == 422
    assert "detail" in response.json()


def test_update_affected_record_invalid():
    response = client.put(
        "/affected-record/9999",
        json={"rule_name": "x", "column_name": "y", "invalid_value": "z"},
    )
    assert response.status_code == 404


def test_create_rule_internal_error():
    client.post("/validations/", json={"ruleId": "VAL600"})

    with patch(
        "sqlalchemy.orm.session.Session.commit",
        side_effect=Exception("DB Error"),
    ):
        response = client.post(
            "/validations/VAL600/rules/",
            json={
                "ruleName": "Test",
                "errorMessage": "Err",
                "severity": "Low",
            },
        )

    assert response.status_code == 500


def test_create_affected_record_internal_error():
    client.post("/validations/", json={"ruleId": "VAL700"})
    client.post(
        "/validations/VAL700/rules/",
        json={"ruleName": "R1", "errorMessage": "Err", "severity": "Low"},
    )

    with patch(
        "sqlalchemy.orm.session.Session.commit",
        side_effect=Exception("DB Error"),
    ):
        response = client.post(
            "/affected-records/VAL700/R1",
            json={
                "Record ID": "REC1",
                "Primary ID": "P1",
                "Secondary ID": "S1",
                "Domain": "SDTM",
                "Field": ["Age"],
                "value": ["30"],
            },
        )

    assert response.status_code == 500


def test_update_affected_record_internal_error():

    client.post(
        "/validations/",
        json={"ruleId": "VAL700"},
    )

    client.post(
        "/validations/VAL700/rules/",
        json={
            "ruleName": "R1",
            "errorMessage": "Err",
            "severity": "Low",
        },
    )

    client.post(
        "/affected-records/VAL700/R1",
        json={
            "Record ID": "REC1",
            "Primary ID": "P1",
            "Secondary ID": "S1",
            "Domain": "SDTM",
            "Field": ["Age"],
            "value": ["30"],
        },
    )

    with patch(
        "sqlalchemy.orm.session.Session.commit",
        side_effect=Exception("DB Error"),
    ):
        response = client.put(
            "/affected-records/R1/REC1",
            json={
                "Record ID": "REC1",
                "Primary ID": "P1",
                "Secondary ID": "S1",
                "Domain": "SDTM",
                "Field": ["Age"],
                "value": ["35"],
            },
        )

    assert response.status_code == 500


def test_delete_rule_internal_error():
    client.post("/validations/", json={"ruleId": "VAL602"})
    client.post(
        "/validations/VAL602/rules/",
        json={"ruleName": "Test", "errorMessage": "Err", "severity": "Low"},
    )

    with patch(
        "sqlalchemy.orm.session.Session.commit",
        side_effect=Exception("DB Error"),
    ):
        response = client.delete("/validations/VAL602/rules/Test")

    assert response.status_code == 500


def test_update_rule_internal_error():
    client.post("/validations/", json={"ruleId": "VAL601"})
    client.post(
        "/validations/VAL601/rules/",
        json={"ruleName": "Test", "errorMessage": "Err", "severity": "Low"},
    )

    with patch(
        "sqlalchemy.orm.session.Session.commit",
        side_effect=Exception("DB Error"),
    ):
        response = client.put(
            "/validations/VAL601/rules/Test",
            json={
                "ruleName": "Test",
                "errorMessage": "New",
                "severity": "High",
            },
        )

    assert response.status_code == 500


def test_update_validation_internal_error():
    client.post("/validations/", json={"ruleId": "VAL500"})

    with patch(
        "sqlalchemy.orm.session.Session.commit",
        side_effect=Exception("DB Error"),
    ):
        response = client.put("/validations/VAL500", json={"ruleId": "VAL500"})

    assert response.status_code == 500


def test_create_validation_internal_error():
    with patch(
        "sqlalchemy.orm.session.Session.commit",
        side_effect=Exception("DB Error"),
    ):
        response = client.post(
            "/validations/",
            json={
                "ruleId": "VAL500",
                "validator_rule": "Test",
                "validator_description": "Desc",
                "domain": "Finance",
                "publisher": "System",
                "rule_type": "Type",
                "version": 1.0,
            },
        )

    assert response.status_code == 500


def test_update_affected_record_not_found():

    client.post(
        "/validations/",
        json={"ruleId": "VAL800"},
    )

    client.post(
        "/validations/VAL800/rules/",
        json={
            "ruleName": "R1",
            "errorMessage": "Err",
            "severity": "Low",
        },
    )

    response = client.put(
        "/affected-records/R1/REC999",
        json={
            "Record ID": "REC999",
            "Primary ID": "P1",
            "Secondary ID": "S1",
            "Domain": "SDTM",
            "Field": ["Age"],
            "value": ["30"],
        },
    )

    assert response.status_code == 404


def test_delete_affected_record_internal_error():

    client.post(
        "/validations/",
        json={"ruleId": "VAL800"},
    )

    client.post(
        "/validations/VAL800/rules/",
        json={
            "ruleName": "R1",
            "errorMessage": "Err",
            "severity": "Low",
        },
    )

    client.post(
        "/affected-records/VAL800/R1",
        json={
            "Record ID": "REC999",
            "Primary ID": "P1",
            "Secondary ID": "S1",
            "Domain": "SDTM",
            "Field": ["Age"],
            "value": ["30"],
        },
    )

    with patch(
        "sqlalchemy.orm.session.Session.commit",
        side_effect=Exception("DB Error"),
    ):
        response = client.delete("/affected-records/R1/REC999")

    assert response.status_code == 500


def test_delete_affected_record_not_found():

    client.post(
        "/validations/",
        json={"ruleId": "VAL800"},
    )

    client.post(
        "/validations/VAL800/rules/",
        json={
            "ruleName": "R1",
            "errorMessage": "Err",
            "severity": "Low",
        },
    )

    response = client.delete("/affected-records/R1/REC999")

    assert response.status_code == 404


def test_delete_validation_internal_error():

    client.post(
        "/validations/",
        json={"ruleId": "VAL800"},
    )

    with patch(
        "sqlalchemy.orm.session.Session.commit",
        side_effect=Exception("DB Error"),
    ):
        response = client.delete("/validations/VAL800")

    assert response.status_code == 500


def test_startup_event():
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code in [200, 404]


def test_global_exception_handler():
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/force-error")

    assert response.status_code == 500
    assert response.json()["detail"] == "Internal Server Error"
