"""US-08: each page has its own transcription. US-09: recommendation history."""
import io


from app.pipeline import ocr, worker

from test_pipeline import page

QUESTION = {"number": 1, "prompt": "p", "max_mark": 2, "model_answer": "Oxygen is released.",
            "criteria": [{"description": "Oxygen is released", "weight": 2}]}


def two_page_answer(c, monkeypatch):
    monkeypatch.setenv("SCRIPTMARK_SCORER", "lexical")
    texts = iter(["Oxygen is released", "second page words"])
    monkeypatch.setattr(ocr, "recognise", lambda images: (next(texts), 0.9))
    monkeypatch.setattr(ocr, "looks_upside_down", lambda img: False)
    exam = c.post("/api/exams", json={"title": "T", "course": "C", "exam_date": "2026-01-01"}).json()["id"]
    question = c.post(f"/api/exams/{exam}/questions", json=QUESTION).json()["id"]
    data = io.BytesIO()
    first = page()
    first.save(data, "PDF", save_all=True, append_images=[page()])
    sid = c.post(f"/api/exams/{exam}/submissions", files=[("files", ("two.pdf", data.getvalue()))]).json()["accepted"][0]["id"]
    worker.run_pending()
    return question, c.get(f"/api/submissions/{sid}").json()["answers"][0]


def test_text_is_kept_and_edited_per_page(alice, monkeypatch):
    _, a = two_page_answer(alice, monkeypatch)
    assert [(p["page"], p["ocr"]) for p in a["page_texts"]] == [(1, "Oxygen is released"), (2, "second page words")]
    url = f"/api/answers/{a['id']}/text"
    assert alice.put(url, json={"text": "x"}).status_code == 400
    assert alice.put(url, json={"text": "x", "page": 3}).status_code == 400
    a = alice.put(url, json={"text": "fixed", "page": 2}).json()
    assert a["page_texts"][1]["edited"] == "fixed" and a["page_texts"][1]["ocr"] == "second page words"
    assert a["page_texts"][0]["edited"] is None
    assert a["edited_text"] == "Oxygen is released\nfixed"


def test_history_marks_older_recommendations(alice, monkeypatch):
    question, a = two_page_answer(alice, monkeypatch)
    assert len(a["history"]) == 1 and a["history"][0]["current"] and a["history"][0]["changed"] == []
    alice.put(f"/api/answers/{a['id']}/text", json={"text": "nothing relevant", "page": 1})
    a = alice.post(f"/api/answers/{a['id']}/rescore").json()
    newest, oldest = a["history"]
    assert newest["current"] and not oldest["current"] and oldest["changed"] == ["answer text"]
    assert len(alice.post(f"/api/answers/{a['id']}/rescore").json()["history"]) == 2  # identical: not repeated
    alice.put(f"/api/questions/{question}", json=QUESTION | {"model_answer": "Different."})
    sid_history = alice.post(f"/api/answers/{a['id']}/rescore").json()["history"]
    assert len(sid_history) == 3 and sid_history[0]["current"] and "marking setup" in sid_history[1]["changed"]
