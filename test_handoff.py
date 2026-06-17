from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import pytest

from main import app
from database import Base, get_db

SQLALCHEMY_DATABASE_URL = "sqlite:///./test_handoff.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False}
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


def create_shift(shift_name, shift_date, oncall_person):
    response = client.post(
        "/shifts/",
        json={
            "shift_name": shift_name,
            "shift_date": shift_date,
            "oncall_person": oncall_person,
        },
    )
    return response.json()


def create_risk(shift_id, title, severity="medium"):
    response = client.post(
        "/risks/",
        json={
            "shift_id": shift_id,
            "title": title,
            "severity": severity,
            "assignee": "test",
        },
    )
    return response.json()


def create_handoff(from_shift_id, to_shift_id):
    response = client.post(
        "/handoffs/",
        json={
            "from_shift_id": from_shift_id,
            "to_shift_id": to_shift_id,
            "handed_by": "张三",
            "received_by": "李四",
            "handoff_notes": "交接备注",
        },
    )
    return response


class TestHandoffRejectionScenarios:

    def test_same_shift_handoff_rejected(self):
        shift = create_shift("白班", "2026-06-18", "张三")
        shift_id = shift["id"]

        response = create_handoff(shift_id, shift_id)

        assert response.status_code == 400
        assert response.json()["detail"] == "交班班次与接班班次不能相同"

    def test_nonexistent_from_shift_rejected(self):
        shift = create_shift("白班", "2026-06-18", "张三")

        response = create_handoff(999, shift["id"])

        assert response.status_code == 404
        assert response.json()["detail"] == "交班班次不存在"

    def test_nonexistent_to_shift_rejected(self):
        shift = create_shift("白班", "2026-06-18", "张三")

        response = create_handoff(shift["id"], 999)

        assert response.status_code == 404
        assert response.json()["detail"] == "接班班次不存在"

    def test_closed_from_shift_rejected(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")

        client.post(f"/shifts/{shift1['id']}/close")

        response = create_handoff(shift1["id"], shift2["id"])

        assert response.status_code == 400
        assert response.json()["detail"] == "交班班次已关闭，无法再次交接"

    def test_closed_to_shift_rejected(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")

        client.post(f"/shifts/{shift2['id']}/close")

        response = create_handoff(shift1["id"], shift2["id"])

        assert response.status_code == 400
        assert response.json()["detail"] == "接班班次已关闭，无法作为接班班次"

    def test_both_shifts_closed_rejected(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")

        client.post(f"/shifts/{shift1['id']}/close")
        client.post(f"/shifts/{shift2['id']}/close")

        response = create_handoff(shift1["id"], shift2["id"])

        assert response.status_code == 400
        assert response.json()["detail"] == "交班班次已关闭，无法再次交接"


class TestHandoffSuccessScenarios:

    def test_normal_handoff_updates_shift_statuses(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")

        response = create_handoff(shift1["id"], shift2["id"])

        assert response.status_code == 200

        updated_from = client.get(f"/shifts/{shift1['id']}").json()
        updated_to = client.get(f"/shifts/{shift2['id']}").json()

        assert updated_from["is_active"] is False
        assert updated_from["end_time"] is not None
        assert updated_to["is_active"] is True

    def test_handoff_rolls_over_open_risks(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")

        risk1 = create_risk(shift1["id"], "数据库告警", "high")
        risk2 = create_risk(shift1["id"], "磁盘告警", "medium")

        client.put(
            f"/risks/{risk2['id']}",
            json={"status": "resolved", "resolution": "已清理空间"},
        )

        response = create_handoff(shift1["id"], shift2["id"])
        assert response.status_code == 200

        from_risks = client.get(f"/risks/?shift_id={shift1['id']}").json()
        to_risks = client.get(f"/risks/?shift_id={shift2['id']}").json()

        from_open = [r for r in from_risks if r["status"] == "open"]
        from_rolled = [r for r in from_risks if r["status"] == "rolled_over"]
        from_resolved = [r for r in from_risks if r["status"] == "resolved"]

        assert len(from_open) == 0
        assert len(from_rolled) == 1
        assert len(from_resolved) == 1
        assert len(to_risks) == 1
        assert to_risks[0]["status"] == "open"
        assert to_risks[0]["rolled_over"] is True
        assert to_risks[0]["original_shift_id"] == shift1["id"]
        assert to_risks[0]["title"] == "数据库告警"

    def test_reject_handoff_after_successful_handoff(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")

        response = create_handoff(shift1["id"], shift2["id"])
        assert response.status_code == 200

        response2 = create_handoff(shift1["id"], shift2["id"])
        assert response2.status_code == 400
        assert response2.json()["detail"] == "交班班次已关闭，无法再次交接"

    def test_handoff_to_already_active_shift(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")
        shift3 = create_shift("中班", "2026-06-19", "王五")

        response = create_handoff(shift1["id"], shift2["id"])
        assert response.status_code == 200

        response2 = create_handoff(shift2["id"], shift3["id"])
        assert response2.status_code == 200

        updated_shift1 = client.get(f"/shifts/{shift1['id']}").json()
        updated_shift2 = client.get(f"/shifts/{shift2['id']}").json()
        updated_shift3 = client.get(f"/shifts/{shift3['id']}").json()

        assert updated_shift1["is_active"] is False
        assert updated_shift2["is_active"] is False
        assert updated_shift3["is_active"] is True


class TestHandoffTransactionIntegrity:

    def test_shift_summary_after_handoff(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")

        create_risk(shift1["id"], "风险1", "high")
        create_risk(shift1["id"], "风险2", "medium")
        create_risk(shift1["id"], "风险3", "low")

        create_handoff(shift1["id"], shift2["id"])

        summary1 = client.get(f"/shifts/{shift1['id']}/summary").json()
        summary2 = client.get(f"/shifts/{shift2['id']}/summary").json()

        assert summary1["total_risks"] == 3
        assert summary1["open_risks"] == 0
        assert summary1["resolved_risks"] == 0
        assert summary1["rolled_over_risks"] == 3

        assert summary2["total_risks"] == 3
        assert summary2["open_risks"] == 3
        assert summary2["resolved_risks"] == 0
        assert summary2["rolled_over_risks"] == 0

    def test_shift_summary_rolled_over_after_multi_handoff(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")
        shift3 = create_shift("中班", "2026-06-19", "王五")

        create_risk(shift1["id"], "风险1", "high")
        create_risk(shift1["id"], "风险2", "medium")

        create_handoff(shift1["id"], shift2["id"])
        create_handoff(shift2["id"], shift3["id"])

        summary1 = client.get(f"/shifts/{shift1['id']}/summary").json()
        summary2 = client.get(f"/shifts/{shift2['id']}/summary").json()
        summary3 = client.get(f"/shifts/{shift3['id']}/summary").json()

        assert summary1["total_risks"] == 2
        assert summary1["open_risks"] == 0
        assert summary1["rolled_over_risks"] == 2

        assert summary2["total_risks"] == 2
        assert summary2["open_risks"] == 0
        assert summary2["rolled_over_risks"] == 2

        assert summary3["total_risks"] == 2
        assert summary3["open_risks"] == 2
        assert summary3["rolled_over_risks"] == 0

    def test_shift_summary_exceeds_default_pagination_limit(self):
        shift = create_shift("白班", "2026-06-18", "张三")
        for i in range(105):
            create_risk(shift["id"], f"风险{i:03d}", "low")

        summary = client.get(f"/shifts/{shift['id']}/summary").json()

        assert summary["total_risks"] == 105
        assert summary["open_risks"] == 105
        assert summary["resolved_risks"] == 0
        assert summary["rolled_over_risks"] == 0

    def test_shift_summary_mixed_status_counts(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")

        r1 = create_risk(shift1["id"], "滚动风险", "high")
        r2 = create_risk(shift1["id"], "解决风险", "medium")
        r3 = create_risk(shift1["id"], "未处理风险", "low")

        client.put(
            f"/risks/{r2['id']}",
            json={"status": "resolved", "resolution": "已修复"},
        )

        create_handoff(shift1["id"], shift2["id"])

        summary1 = client.get(f"/shifts/{shift1['id']}/summary").json()
        summary2 = client.get(f"/shifts/{shift2['id']}/summary").json()

        assert summary1["total_risks"] == 3
        assert summary1["open_risks"] == 0
        assert summary1["resolved_risks"] == 1
        assert summary1["rolled_over_risks"] == 2

        assert summary2["total_risks"] == 2
        assert summary2["open_risks"] == 2
        assert summary2["resolved_risks"] == 0
        assert summary2["rolled_over_risks"] == 0

    def test_rejected_handoff_does_not_modify_anything(self):
        shift1 = create_shift("白班", "2026-06-18", "张三")
        shift2 = create_shift("夜班", "2026-06-18", "李四")

        create_risk(shift1["id"], "风险1", "high")

        client.post(f"/shifts/{shift2['id']}/close")

        response = create_handoff(shift1["id"], shift2["id"])
        assert response.status_code == 400

        updated_shift1 = client.get(f"/shifts/{shift1['id']}").json()
        updated_shift2 = client.get(f"/shifts/{shift2['id']}").json()
        risks = client.get(f"/risks/?shift_id={shift1['id']}").json()
        to_risks = client.get(f"/risks/?shift_id={shift2['id']}").json()

        assert updated_shift1["is_active"] is True
        assert updated_shift1["end_time"] is None
        assert updated_shift2["is_active"] is False
        assert len(risks) == 1
        assert risks[0]["status"] == "open"
        assert len(to_risks) == 0
