"""赤潮解除核验工作流测试。

覆盖业务规则：

1. 两次低藻密度观测须来自同一海域的不同日期，重复提交同次采样只计一次；
2. 缺一个日期不能受理解除，赤潮保留处置；
3. 已确认出航的复采不被未受理的解除动作撤销；
4. 已消散事件事后补录/更正观测，旧回执保持不变（无静默改动）；
5. 同一时点只有一个生效回执；
6. 迟到高值更正与确认消散交叉时，受理被拦截，航次确认页可核对复采去留。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.relief import LOW_DENSITY_LIMIT

client = TestClient(app)


@pytest.fixture()
def red_tide_case() -> int:
    """新建一条持续中的赤潮记录，返回其 id。"""
    resp = client.post("/api/red_tide_alert", json={
        "values": {
            "发生海域": "测试海域",
            "优势藻种": "测试藻",
            "藻密度": "32000",
            "影响面积": "12.0",
            "持续天数": "4",
            "记录人": "值班员甲",
            "发现日期": "2026-06-10",
            "备注说明": "解除核验流程测试",
        }
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    return int(body["entry"]["id"])


def _add_observation(rt_id: int, date: str, density: str, sea_area: str | None = None):
    return client.post(f"/api/red-tide-relief/cases/{rt_id}/observations", json={
        "观测日期": date,
        "藻密度": density,
        "观测海域": sea_area,
        "观测人": "值班员甲",
    })


class TestObservationDeduplication:
    def test_same_day_resubmit_counts_once(self, red_tide_case):
        rt_id = red_tide_case
        r1 = _add_observation(rt_id, "2026-06-12", "8000")
        assert r1.status_code == 200 and r1.json()["ok"]
        # 同日期重送 12 日：只计一次
        r_dup = _add_observation(rt_id, "2026-06-12", "7500")
        assert r_dup.status_code == 200
        assert "重复提交只计一次" in r_dup.json()["message"]

        case = client.get(f"/api/red-tide-relief/cases/{rt_id}").json()
        assert case["合格观测日期"] == ["2026-06-12"]
        assert len(case["观测列表"]) == 2  # 记录都保留，但合格日期只有一个

    def test_other_sea_area_observation_rejected(self, red_tide_case):
        rt_id = red_tide_case
        resp = _add_observation(rt_id, "2026-06-12", "8000", sea_area="其他海域")
        assert resp.status_code == 400
        assert "同一海域" in resp.json()["detail"]

    def test_high_density_observation_not_qualified(self, red_tide_case):
        rt_id = red_tide_case
        resp = _add_observation(rt_id, "2026-06-12", str(LOW_DENSITY_LIMIT + 1))
        assert resp.status_code == 200
        case = client.get(f"/api/red-tide-relief/cases/{rt_id}").json()
        assert case["合格观测日期"] == []


class TestReliefReviewGuard:
    def test_missing_one_date_keeps_handling(self, red_tide_case):
        rt_id = red_tide_case
        _add_observation(rt_id, "2026-06-12", "8000")
        _add_observation(rt_id, "2026-06-12", "7000")  # 重复，不计第二个日期
        sub = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests", json={
            "计划复采日期": "2026-06-14",
            "提交人": "值班员甲",
        })
        assert sub.status_code == 200
        request_id = sub.json()["entry"]["解除核验请求"][-1]["请求编号"]

        # 材料不够两次合格观测，受理必须被拦截
        review = client.post(f"/api/red-tide-relief/requests/{request_id}/review", json={
            "结论": "受理",
            "核验人": "负责人乙",
        })
        assert review.status_code == 400
        assert "两个不同日期" in review.json()["detail"]

        entry = client.get(f"/api/red_tide_alert/{rt_id}").json()
        assert entry["status"] != "已消散", "缺日期时赤潮必须保留处置"
        assert entry.get("生效回执编号") is None

    def test_two_dates_accepted_creates_receipt_and_dissipates(self, red_tide_case):
        rt_id = red_tide_case
        _add_observation(rt_id, "2026-06-12", "8000")
        _add_observation(rt_id, "2026-06-12", "7000")  # 重复
        _add_observation(rt_id, "2026-06-13", "6500")
        sub = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests", json={
            "计划复采日期": "2026-06-14",
        })
        request_id = sub.json()["entry"]["解除核验请求"][-1]["请求编号"]

        review = client.post(f"/api/red-tide-relief/requests/{request_id}/review", json={
            "结论": "受理",
            "核验人": "负责人乙",
        })
        assert review.status_code == 200
        entry = review.json()["entry"]
        assert entry["status"] == "已消散"
        assert entry["生效回执编号"] == "RR-{}-1".format(rt_id)

        case = client.get(f"/api/red-tide-relief/cases/{rt_id}").json()
        receipt = case["回执列表"][0]
        assert receipt["结果"] == "受理解除"
        assert receipt["合格观测日期"] == ["2026-06-12", "2026-06-13"]
        assert receipt["合格观测日期数"] == 2

    def test_direct_dissolve_action_blocked_without_receipt(self, red_tide_case):
        rt_id = red_tide_case
        resp = client.post(f"/api/red_tide_alert/{rt_id}/actions", json={"action": "确认消散"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is False
        assert "解除核验" in body["message"]
        entry = client.get(f"/api/red_tide_alert/{rt_id}").json()
        assert entry["status"] != "已消散"


class TestVoyageLinkAndConfirmation:
    def test_voyage_created_as_claimable_resampling_item(self, red_tide_case):
        rt_id = red_tide_case
        sub = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests", json={
            "计划复采日期": "2026-06-14",
        })
        assert sub.status_code == 200
        plan = sub.json()["entry"]["复采安排"]
        voyage_id = plan["航次id"]

        # 航次列表可查到复采项
        voyage = client.get(f"/api/research_voyage/{voyage_id}").json()
        assert voyage["航次编号"] == f"RT-RELIEF-{rt_id}"
        items = voyage["复采安排"]
        assert len(items) == 1
        assert items[0]["赤潮记录"] == rt_id
        assert items[0]["领取状态"] == "待领取"

    def test_confirmed_voyage_survives_unaccepted_relief_and_safety_kept(self, red_tide_case):
        rt_id = red_tide_case
        _add_observation(rt_id, "2026-06-12", "8000")  # 只有一个日期
        sub = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests", json={
            "计划复采日期": "2026-06-14",
        })
        request_id = sub.json()["entry"]["解除核验请求"][-1]["请求编号"]
        voyage_id = sub.json()["entry"]["复采安排"]["航次id"]

        # 负责人继续确认出航（解除尚未受理）
        action = client.post(f"/api/research_voyage/{voyage_id}/actions", json={"action": "确认出航"})
        assert action.status_code == 200 and action.json()["ok"]
        voyage = action.json()["entry"]
        assert voyage["status"] == "已确认"
        assert voyage["复采安排"][0]["领取状态"] == "已确认"
        assert any(task["类型"] == "出航安全确认" for task in voyage["安全任务"])

        # 受理被拦截：复采项与安全任务不得被撤销
        blocked = client.post(f"/api/red-tide-relief/requests/{request_id}/review", json={
            "结论": "受理",
        })
        assert blocked.status_code == 400
        voyage_after = client.get(f"/api/research_voyage/{voyage_id}").json()
        assert voyage_after["status"] == "已确认"
        assert voyage_after["复采安排"][0]["领取状态"] == "已确认"
        assert any(task["类型"] == "出航安全确认" for task in voyage_after["安全任务"])

        # 不予受理：受理后显示安排处置结果，安全任务保留
        reject = client.post(f"/api/red-tide-relief/requests/{request_id}/review", json={
            "结论": "不予受理",
            "意见": "观测不足，继续复采",
        })
        assert reject.status_code == 200
        voyage_final = client.get(f"/api/research_voyage/{voyage_id}").json()
        assert "不予受理" in voyage_final["复采安排"][0]["处置结果"]
        assert any(task["类型"] == "出航安全确认" for task in voyage_final["安全任务"])

        confirm = client.get(f"/api/red-tide-relief/voyages/{voyage_id}/confirmation").json()
        task = confirm["复采任务"][0]
        assert task["复采判定"] == "继续进行"
        assert task["生效回执"]["结果"] == "不予受理"

    def test_accepted_relief_writes_disposal_but_keeps_safety_tasks(self, red_tide_case):
        rt_id = red_tide_case
        _add_observation(rt_id, "2026-06-12", "8000")
        _add_observation(rt_id, "2026-06-13", "6500")
        sub = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests", json={
            "计划复采日期": "2026-06-14",
        })
        request_id = sub.json()["entry"]["解除核验请求"][-1]["请求编号"]
        voyage_id = sub.json()["entry"]["复采安排"]["航次id"]
        client.post(f"/api/research_voyage/{voyage_id}/actions", json={"action": "确认出航"})

        review = client.post(f"/api/red-tide-relief/requests/{request_id}/review", json={
            "结论": "受理",
        })
        assert review.status_code == 200
        voyage = client.get(f"/api/research_voyage/{voyage_id}").json()
        assert "解除已受理" in voyage["复采安排"][0]["处置结果"]
        assert any(task["类型"] == "出航安全确认" for task in voyage["安全任务"]), "已确认安全任务须保留"

        confirm = client.get(f"/api/red-tide-relief/voyages/{voyage_id}/confirmation").json()
        task = confirm["复采任务"][0]
        assert task["复采判定"] == "终止复采"
        assert task["生效回执"]["结果"] == "受理解除"


class TestLateCorrectionCrossingDissolve:
    def test_late_high_value_correction_blocks_acceptance(self, red_tide_case):
        rt_id = red_tide_case
        # 同一海域 6/12、6/13 两个合格值，另重送 6/12
        _add_observation(rt_id, "2026-06-12", "8000")
        _add_observation(rt_id, "2026-06-13", "6500")
        _add_observation(rt_id, "2026-06-12", "7000")
        sub = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests", json={
            "计划复采日期": "2026-06-14",
        })
        request_id = sub.json()["entry"]["解除核验请求"][-1]["请求编号"]
        voyage_id = sub.json()["entry"]["复采安排"]["航次id"]

        # 13 日晚到的高值更正与确认消散交叉：13 日实测改为高藻密度
        case_before = client.get(f"/api/red-tide-relief/cases/{rt_id}").json()
        obs_13 = next(o for o in case_before["观测列表"] if o["观测日期"] == "2026-06-13" and o["合格"])
        correction = client.post(
            f"/api/red-tide-relief/cases/{rt_id}/observations/{obs_13['id']}/correction",
            json={"新藻密度": "42000", "更正说明": "现场迟到报告：13日实测藻密度偏高"},
        )
        assert correction.status_code == 200

        case_after = client.get(f"/api/red-tide-relief/cases/{rt_id}").json()
        assert case_after["合格观测日期"] == ["2026-06-12"], "高值更正后只剩 12 日合格"

        # 确认消散（受理）被拦截
        review = client.post(f"/api/red-tide-relief/requests/{request_id}/review", json={
            "结论": "受理",
        })
        assert review.status_code == 400
        assert "两个不同日期" in review.json()["detail"]
        entry = client.get(f"/api/red_tide_alert/{rt_id}").json()
        assert entry["status"] != "已消散"

        # 航次确认页打开任务详情：复采继续进行、需等待确认，无生效回执
        confirm = client.get(f"/api/red-tide-relief/voyages/{voyage_id}/confirmation").json()
        task = confirm["复采任务"][0]
        assert task["复采判定"] == "继续进行"
        assert task["核验就绪"] is False
        assert "等待确认" in task["处置提示"]
        assert task["生效回执"] is None

    def test_receipt_immutable_after_late_observations(self, red_tide_case):
        rt_id = red_tide_case
        _add_observation(rt_id, "2026-06-12", "8000")
        _add_observation(rt_id, "2026-06-13", "6500")
        sub = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests", json={
            "计划复采日期": "2026-06-14",
        })
        request_id = sub.json()["entry"]["解除核验请求"][-1]["请求编号"]
        review = client.post(f"/api/red-tide-relief/requests/{request_id}/review", json={
            "结论": "受理",
            "核验人": "负责人乙",
        })
        assert review.status_code == 200

        case = client.get(f"/api/red-tide-relief/cases/{rt_id}").json()
        receipt_before = case["回执列表"][0]
        active_id = case["生效回执编号"]
        assert receipt_before["回执编号"] == active_id

        # 已消散事件后来补录观测与迟到更正
        _add_observation(rt_id, "2026-06-15", "9000")
        obs_13 = next(o for o in case["观测列表"] if o["观测日期"] == "2026-06-13" and o["合格"])
        correction = client.post(
            f"/api/red-tide-relief/cases/{rt_id}/observations/{obs_13['id']}/correction",
            json={"新藻密度": "50000", "更正说明": "迟到报告"},
        )
        assert correction.status_code == 200
        assert "保持原样不变" in correction.json()["message"]

        case_after = client.get(f"/api/red-tide-relief/cases/{rt_id}").json()
        receipt_after = next(r for r in case_after["回执列表"] if r["回执编号"] == active_id)
        assert receipt_after == receipt_before, "旧回执不得被无声改动"
        assert case_after["生效回执编号"] == active_id

        # 直接确认消散动作在已有受理回执时放行，且不产生第二份回执
        action = client.post(f"/api/red_tide_alert/{rt_id}/actions", json={"action": "确认消散"})
        assert action.status_code == 200 and action.json()["ok"]
        case_final = client.get(f"/api/red-tide-relief/cases/{rt_id}").json()
        assert len(case_final["回执列表"]) == 1
        assert case_final["生效回执编号"] == active_id


class TestSingleActiveReceipt:
    def test_only_one_active_receipt_at_a_time(self, red_tide_case):
        rt_id = red_tide_case
        _add_observation(rt_id, "2026-06-12", "8000")
        _add_observation(rt_id, "2026-06-13", "6500")

        first = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests",
                            json={"计划复采日期": "2026-06-14"})
        first_id = first.json()["entry"]["解除核验请求"][-1]["请求编号"]
        client.post(f"/api/red-tide-relief/requests/{first_id}/review", json={"结论": "受理"})

        # 新请求走不予受理：生成第二份回执，生效指针切到新回执，旧回执仍保留
        second = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests",
                             json={"计划复采日期": "2026-06-20"})
        second_id = second.json()["entry"]["解除核验请求"][-1]["请求编号"]
        review = client.post(f"/api/red-tide-relief/requests/{second_id}/review",
                             json={"结论": "不予受理", "意见": "复核流程留痕"})
        assert review.status_code == 200

        case = client.get(f"/api/red-tide-relief/cases/{rt_id}").json()
        assert len(case["回执列表"]) == 2
        active = next(r for r in case["回执列表"] if r["回执编号"] == case["生效回执编号"])
        assert active["结果"] == "不予受理"
        # 历史受理回执未被改动
        historical = next(r for r in case["回执列表"] if r["结果"] == "受理解除")
        assert historical["合格观测日期"] == ["2026-06-12", "2026-06-13"]

    def test_duplicate_pending_request_rejected(self, red_tide_case):
        rt_id = red_tide_case
        client.post(f"/api/red-tide-relief/cases/{rt_id}/requests",
                    json={"计划复采日期": "2026-06-14"})
        again = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests",
                            json={"计划复采日期": "2026-06-15"})
        assert again.status_code == 200
        assert "不重复提交" in again.json()["message"]
        case = client.get(f"/api/red-tide-relief/cases/{rt_id}").json()
        assert len(case["核验请求"]) == 1


class TestVoyageListAndSeedCompatibility:
    def test_resampling_item_visible_in_voyage_list(self, red_tide_case):
        rt_id = red_tide_case
        sub = client.post(f"/api/red-tide-relief/cases/{rt_id}/requests",
                          json={"计划复采日期": "2026-06-14"})
        voyage_id = sub.json()["entry"]["复采安排"]["航次id"]
        listing = client.get("/api/research_voyage").json()["items"]
        voyage = next(row for row in listing if int(row["id"]) == voyage_id)
        assert any(int(item["赤潮记录"]) == rt_id for item in voyage["复采安排"])

    def test_legacy_dissolved_seed_allows_idempotent_action(self):
        """种子里历史已消散记录没有回执，确认消散动作保持幂等不报错。"""
        dissolved = next(
            row for row in client.get("/api/red_tide_alert", params={"status": "已消散"}).json()["items"]
        )
        resp = client.post(f"/api/red_tide_alert/{dissolved['id']}/actions",
                           json={"action": "确认消散"})
        assert resp.status_code == 200
        assert resp.json()["ok"] is True
