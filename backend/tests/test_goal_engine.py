from datetime import date

from app.goal_engine import (GoalInput, add_months, build_plan, capacity, expected_saved, months_left, what_if)

TODAY = date(2027, 1, 15)


def g(id=1, target=500000, saved=100000, due=date(2027, 9, 1), created=date(2026, 12, 1), name="Car"):
    return GoalInput(id, name, target, saved, due, created)


def test_months_left():
    assert months_left(TODAY, date(2027, 1, 31)) == 1
    assert months_left(TODAY, date(2027, 9, 1)) == 8
    assert months_left(TODAY, date(2026, 12, 31)) == 0


def test_capacity_floors_average():
    assert capacity([100000, 50001]) == 75000
    assert capacity([]) is None


def test_on_track_when_capacity_covers_it():
    p = build_plan([g()], [100000, 100000, 100000], TODAY)
    gp = p.goals[0]
    assert gp.remaining_cents == 400000
    assert gp.required_monthly_cents == 50000  # 400000 / 8
    assert gp.status == "on_track"
    assert p.shortfall_cents == 0


def test_required_rounds_up_so_target_is_reached():
    p = build_plan([g(target=100001, saved=0, due=date(2027, 4, 1))], [], TODAY)
    assert p.goals[0].required_monthly_cents == 33334  # 3 months, ceil
    assert p.goals[0].required_monthly_cents * 3 >= 100001


def test_earliest_goal_funded_first_and_later_one_at_risk():
    trip = g(id=2, name="Trip", target=120000, saved=0, due=date(2027, 4, 1))  # needs 40000/mo
    car = g(id=1, name="Car", target=500000, saved=100000, due=date(2027, 9, 1))  # needs 50000/mo
    p = build_plan([car, trip], [60000], TODAY)
    by = {x.name: x for x in p.goals}
    assert [x.name for x in p.goals] == ["Trip", "Car"]
    assert by["Trip"].status == "on_track" and by["Trip"].allocated_monthly_cents == 40000
    assert by["Car"].status == "at_risk" and by["Car"].allocated_monthly_cents == 20000
    assert by["Car"].projected_date == add_months(TODAY, 20 - 1)  # 400000 / 20000 = 20 months
    assert p.total_required_cents == 90000 and p.shortfall_cents == 30000


def test_done_and_overdue():
    p = build_plan([g(saved=500000), g(id=2, due=date(2026, 12, 1))], [50000], TODAY)
    st = {x.id: x.status for x in p.goals}
    assert st == {1: "done", 2: "overdue"}


def test_expected_saved_straight_line():
    goal = g(target=300000, created=date(2027, 1, 1), due=date(2027, 1, 31))
    assert expected_saved(goal, date(2027, 1, 16)) == 300000 * 15 // 30


def test_what_if_finish_date_and_projection():
    w = what_if(g(), 50000, TODAY)
    assert w.months == 8 and w.finish == date(2027, 8, 1) and w.on_time
    assert w.projection[-1][1] == 500000
    assert all(isinstance(c, int) for _, c in w.projection)


def test_what_if_with_category_cut():
    base = what_if(g(), 40000, TODAY)
    cut = what_if(g(), 40000, TODAY, extra_cents=10000, extra_label="Cut dining")
    assert base.months == 10 and not base.on_time
    assert cut.months == 8 and cut.on_time
    assert any(s.label == "Cut dining" and s.cents == 10000 for s in cut.math)


def test_what_if_zero_never_finishes():
    w = what_if(g(), 0, TODAY)
    assert w.finish is None and w.on_time is False
