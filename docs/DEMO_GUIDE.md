# Presentation guide (7 to 10 minutes)

## Ten minutes before

1. Start the app (command in `../README.md`) and open http://127.0.0.1:8000.
2. Sign in as `demo@scriptmark.test`. The password is in `demo.env`.
3. **Warm up the models:** open the exam **Handwriting test**, upload `samples/papers/student-001_q1.png`, wait for "Ready for Review", then delete that paper.
4. Check that the demo exam shows exactly three papers (A, B, C). Delete D, E and F if left over from practice.
5. Have a File Explorer window open on `samples/demo`.

## Script

| Time | Screen and click | Say | Story | Expected |
|---|---|---|---|---|
| 0:00 | Sign-in page. Enter a wrong password, then the right one. | "Teachers sign in. Passwords are hashed, and each teacher sees only their own exams." | US-01 | Red error, then the exam list |
| 0:45 | **+ New Exam**: title, course, date, Save. Then **Exams** in the sidebar, **Edit**, change the course. | "An instructor creates and edits exams." | US-02 | New exam, course changed |
| 1:30 | Open the new exam's **Question & Rubric Setup**. Prompt, maximum 10, model answer, criteria worth 4, 3, 2. | "Each question has a model answer and weighted points. The total is calculated for me." | US-03, US-04 | Badge "Rubric sum: 9 / 10 · Mismatch" |
| 2:30 | Change 2 to 3, **Save Question**. | "The system will not call an exam ready until the marks add up." | US-05 | Green "10 / 10 · Valid", "Ready" |
| 3:00 | **Exams**, **Delete** the new exam, type its title. | "Deleting needs the title typed." | US-02 | Exam gone |
| 3:30 | Open **Computing Fundamentals Exam (demo)**. | "The dashboard shows how many papers are ready, processing or need attention." | US-10 | 3 ready |
| 4:00 | **+ Upload Papers**: choose `D-blurred-page2`, `E-dark-page3`, `F-upside-down-page1` and `A-strong` together, then upload. | "I upload a batch. A is already uploaded, so it is not added twice." | US-06 | 3 accepted, 1 duplicate |
| 4:30 | **Done**. Watch the cards. While they run, continue with step 5:30, then come back. | "Processing happens in the background." | US-10 | Processing count, then Needs Attention 3 |
| 5:00 | Read the three warnings. On D click **Replace Scan**, choose `D-rescanned.pdf`. | "Bad scans are stopped before reading. I replace the scan and it stays the same paper." | US-07 | D keeps its ID and is processed |
| 5:30 | Filter **Ready**, **Open Review** on `B-partial`. Press **Next ›** twice. | "Scan on the left, what the computer read on the right, page by page." | US-08 | Text and question follow the page |
| 6:30 | Question 1 of B. Point at the score, badge, bars and evidence. | "This is only a suggestion. This answer deserves about 7 but got 3, which is why a teacher decides." | US-09 | 3 / 10, "Provisional — Not a Final Grade" |
| 7:30 | Edit a word, **Save Draft**, **Recalculate**, open **Recommendation history**. | "Corrections are saved separately, the old suggestion is kept and marked outdated." | US-08, US-09 | Two history entries |
| 8:15 | **Sign out**, sign in as `other@scriptmark.test` (same password). | "Another teacher sees nothing of mine." | US-01 | "No exams yet" |

D, E and F take a few minutes on a laptop. If D is not finished, carry on and show it at the end.

## Testing real handwriting (do this before presenting)

1. On plain white paper, with a dark pen, write two or three short lines in English, large and well apart.
2. Photograph it straight, in good light, filling the frame with the paper. Copy the JPG to the laptop.
3. Open **Handwriting test**, **+ Upload Papers**, choose the photo.
4. Open Review and compare the text with your writing. Count the wrong words.

Only claim what you saw. The project has **not** measured accuracy on real handwriting. If it reads badly, say so and show that the text can be corrected.

## Likely questions

**What is a model here?** A program that has already learned from many examples. We did not train any; we use them.

**Which models?** TrOCR (Microsoft) reads the handwriting. A DeBERTa "entailment" model checks whether the answer states each rubric point.

**Your design says Sentence-BERT.** It is included (`start.ps1 -SentenceBert`). On our test set its average error was 1.90 marks and DeBERTa's was 1.00, so DeBERTa is the default.

**Why does it need a computer or server?** The models run on it. Here that is this laptop, so student papers never leave it.

**Is it on the internet?** No. It runs on this computer.

**Is it secure?** Argon2 password hashes, a protected session cookie, and an ownership check on every record. HTTPS with TLS 1.3 is available (`-Https`) with a self-signed certificate; a deployed server would need a real one.

**Why PostgreSQL?** It is in our design. It runs from the project folder, so there is nothing separate to install.

**How fast is it?** On this laptop, reading a page of 3 to 6 lines took 9.5 s typically and 11.9 s at worst (target 10 s). Scoring an answer took about 1.2 s (target 5 s).

**Can a student cheat it?** A list of keywords is often rewarded. The app warns about such text, and the teacher decides.

**What is not done?** Approving or changing marks, exports and an audit screen (later sprints), automatic finding of questions on a page, and measured OCR accuracy.
