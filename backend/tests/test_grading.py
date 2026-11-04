"""Grade calculations: weighted averages, periods, class ranking with ties, mentions."""
import pytest

from conftest import auth, register_school
import models_educsn as models
from services import grading


# --------------------------------------------------------------------------- #
# Pure calculation rules
# --------------------------------------------------------------------------- #
def _g(subject, score, coef=1):
    return models.Grade(subject=subject, score=score, coefficient=coef)


def test_weighted_average_uses_subject_coefficients():
    grades = [_g("Maths", 12, 4), _g("Maths", 14, 4), _g("Français", 8, 2)]
    # Maths 13 x 4 = 52, Français 8 x 2 = 16  ->  68 / 6 = 11.33
    assert grading.weighted_average(grades) == 11.33
    lines = {line["subject"]: line for line in grading.subject_lines(grades)}
    maths = lines["Maths"]
    assert (maths["coefficient"], maths["average"], maths["points"], maths["marks_count"]) == (4, 13.0, 52.0, 2)
    assert maths["devoirs_average"] == 13.0 and maths["composition"] is None
    assert lines["Français"]["points"] == 16.0


def test_weighting_changes_the_result_compared_to_a_plain_mean():
    grades = [_g("Maths", 18, 5), _g("EPS", 6, 1)]
    assert grading.weighted_average(grades) == 16.0  # (18*5 + 6) / 6
    assert sum(g.score for g in grades) / len(grades) == 12.0  # what the old code displayed


def test_most_frequent_coefficient_wins_for_a_subject():
    lines = grading.subject_lines([_g("SVT", 10, 3), _g("SVT", 12, 3), _g("SVT", 14, 1)])
    assert lines[0]["coefficient"] == 3


def test_no_marks_means_no_average():
    assert grading.weighted_average([]) is None
    assert grading.mention_for(None) == (None, None)


@pytest.mark.parametrize("avg,mention", [
    (17.5, "Excellent"), (16.0, "Excellent"), (15.99, "Très Bien"), (12.0, "Bien"),
    (10.0, "Assez Bien"), (9.5, "Passable"), (4.0, "Insuffisant"),
])
def test_mention_scale(avg, mention):
    assert grading.mention_for(avg)[0] == mention


def test_rank_labels():
    assert grading.rank_label(1, False) == "1er"
    assert grading.rank_label(2, True) == "2e ex æquo"


# --------------------------------------------------------------------------- #
# Through the API
# --------------------------------------------------------------------------- #
@pytest.fixture(scope="module")
def ranked_class(client):
    d = register_school(client, "Ecole Classement", "dir.classement@test.sn", "freemium", "770000060")
    tok = d["access_token"]
    client.post("/api/students/import", headers=auth(tok), json={"students": [
        {"first_name": n, "last_name": "Test", "class_name": "3ème A"} for n in ("Ada", "Bob", "Cheikh", "Dior", "Sans")
    ]})
    students = {s["first_name"]: s for s in client.get("/api/students", headers=auth(tok)).json()}

    def note(name, subject, score, coef, term="Trimestre 1"):
        r = client.post("/api/grades", headers=auth(tok), json={
            "student_id": students[name]["id"], "subject": subject, "score": score, "coefficient": coef, "term": term})
        assert r.status_code == 200, r.text

    # Ada 15 ; Bob and Cheikh 12 (tie) ; Dior 10 ; "Sans" has no mark
    note("Ada", "Maths", 16, 4)
    note("Ada", "Français", 13, 2)       # (64 + 26) / 6 = 15.00
    note("Bob", "Maths", 12, 4)
    note("Cheikh", "Maths", 10, 2)
    note("Cheikh", "Français", 14, 2)    # (20 + 28) / 4 = 12.00
    note("Dior", "Maths", 10, 3)
    note("Ada", "Maths", 2, 4, term="Trimestre 2")  # another period: must not change term 1
    return tok, students


def test_class_ranking_with_ties(client, ranked_class):
    tok, students = ranked_class
    class_id = students["Ada"]["class_id"]
    r = client.get(f"/api/classes/{class_id}/ranking?term=Trimestre 1", headers=auth(tok))
    assert r.status_code == 200
    ranking = [(x["name"].split()[0], x["average"], x["rank_label"]) for x in r.json()["ranking"]]
    assert ranking == [
        ("Ada", 15.0, "1er"),
        ("Bob", 12.0, "2e ex æquo"),
        ("Cheikh", 12.0, "2e ex æquo"),
        ("Dior", 10.0, "4e"),
    ]


def test_student_report_for_a_period(client, ranked_class):
    tok, students = ranked_class
    r = client.get(f"/api/students/{students['Ada']['id']}/report?term=Trimestre 1", headers=auth(tok))
    rep = r.json()
    assert rep["average"] == 15.0 and rep["total_points"] == 90.0 and rep["total_coefficients"] == 6
    assert rep["rank_label"] == "1er" and rep["ranked_students"] == 4 and rep["class_size"] == 5
    assert rep["mention"] == "Très Bien" and rep["decision"] == "TABLEAU D'HONNEUR"
    assert rep["class_max"] == 15.0 and rep["class_min"] == 10.0 and rep["class_average"] == 12.25

    t2 = client.get(f"/api/students/{students['Ada']['id']}/report?term=Trimestre 2", headers=auth(tok)).json()
    assert t2["average"] == 2.0 and t2["rank_label"] == "1er" and t2["mention"] == "Insuffisant"


def test_profile_and_lists_use_the_current_period(client, ranked_class):
    tok, students = ranked_class
    # Ada's latest mark is in term 2: the profile shows that period
    profile = client.get(f"/api/students/{students['Ada']['id']}", headers=auth(tok)).json()
    assert profile["report"]["term"] == "Trimestre 2" and profile["average"] == 2.0
    bob = client.get(f"/api/students/{students['Bob']['id']}", headers=auth(tok)).json()
    assert bob["average"] == 12.0 and bob["report"]["rank_label"] == "2e ex æquo"
    no_marks = client.get(f"/api/students/{students['Sans']['id']}", headers=auth(tok)).json()
    assert no_marks["average"] is None and no_marks["report"]["rank"] is None


def test_unknown_period_refused(client, ranked_class):
    tok, students = ranked_class
    r = client.post("/api/grades", headers=auth(tok), json={
        "student_id": students["Bob"]["id"], "subject": "Maths", "score": 10, "term": "trimestre1"})
    assert r.status_code == 422
    assert client.get(f"/api/students/{students['Bob']['id']}/report?term=T9", headers=auth(tok)).status_code == 422


def test_report_access_is_scoped(client, ranked_class, world):
    tok, students = ranked_class
    assert client.get(f"/api/students/{students['Ada']['id']}/report", headers=auth(world["tA"])).status_code == 404
    class_id = students["Ada"]["class_id"]
    assert client.get(f"/api/classes/{class_id}/ranking", headers=auth(world["tA"])).status_code == 404
