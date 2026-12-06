# Extraction and Q&A eval report

- Run: 2026-12-05 14:01
- Extraction model: `gemini-3.5-flash-lite`; prompt version: `extraction-v3`
- Q&A model: `gemini-3.5-flash-lite`; prompt version: `qa-v1`
- Pipeline under test: Tesseract OCR + Gemini vision + grounding + validation
- Ground truth: hand-labelled in `eval/ground_truth/`. `hallucinated` means the model
  filled a field the card does not print.

## Summary

| Sample | Fields scored | Accuracy | Wrong | Missed | Hallucinated | OCR-verified | Latency |
|---|---|---|---|---|---|---|---|
| sample1_maharashtra.png | 18 | 100% | 0 | 0 | 0 | 16/16 | 5.3s |
| sample2_delhi.png | 18 | 100% | 0 | 0 | 0 | 11/11 | 8.3s |

### Q&A

`answered anyway` = the model gave an answer to a question the card cannot answer.

| Sample | Questions | Correct | Wrong answer | Wrongly said not stated | Answered anyway | Errors |
|---|---|---|---|---|---|---|
| sample1_maharashtra.png | 10 | 10 | 0 | 0 | 0 | 0 |
| sample2_delhi.png | 10 | 10 | 0 | 0 | 0 | 0 |

## Multiple licences in one image

PASS: 2 candidates, x-centres [0.27, 0.76]

## sample1_maharashtra.png

| Field | Expected | Got | Result |
|---|---|---|---|
| full_name | ROHAN ANIL DESHMUKH | ROHAN ANIL DESHMUKH | ok |
| guardian_name | ANIL VASANT DESHMUKH | ANIL VASANT DESHMUKH | ok |
| licence_number | MH12 20190001234 | MH12 20190001234 | ok |
| date_of_birth | 1990-08-12 | 1990-08-12 | ok |
| date_of_issue | 2019-06-16 | 2019-06-16 | ok |
| date_of_expiry | 2034-06-15 | 2034-06-15 | ok |
| address | Flat No. 302, Sai Residency, Plot No. 12, Karve Nagar, Pune - 411052, Maharashtra | Flat No. 302, Sai Residency, Plot No. 12, Karve Nagar, Pune - 411052, Maharashtra | ok |
| issuing_authority | RTO, Pune | RTO, Pune | ok |
| blood_group | O+ | O+ | ok |
| restrictions | None | None | ok |
| class[LMV].code | LMV | LMV | ok |
| class[LMV].issue_date | 2019-06-16 | 2019-06-16 | ok |
| class[LMV].valid_till | 2034-06-15 | 2034-06-15 | ok |
| class[LMV].note | - | - | ok |
| class[MCWG].code | MCWG | MCWG | ok |
| class[MCWG].issue_date | 2019-06-16 | 2019-06-16 | ok |
| class[MCWG].valid_till | 2034-06-15 | 2034-06-15 | ok |
| class[MCWG].note | - | - | ok |

### Q&A: sample1_maharashtra.png

| Question | Expected | Answer | Result |
|---|---|---|---|
| What is the licence expiry date? | answer | The licence expiry date is 15-06-2034. (found) | ok |
| What vehicles is this person authorised to drive? | answer | The person is authorised to drive LMV and MCWG classes of vehicles. (found) | ok |
| What is the licence number? | answer | The licence number is MH12 20190001234. (found) | ok |
| When was the licence issued? | answer | The licence was issued on 16-06-2019. (found) | ok |
| Which authority issued it? | answer | The issuing authority is RTO, Pune. (found) | ok |
| What is the holder's father's name? | answer | The holder's father's/guardian's name is ANIL VASANT DESHMUKH. (found) | ok |
| What is the holder's nationality? | not stated | The holder's nationality is not stated on the document. (not found) | ok |
| What is the holder's phone number? | not stated | The holder's phone number is not stated on the document. (not found) | ok |
| What is the holder's height? | not stated | It is not stated on the document. (not found) | ok |
| Is the holder an organ donor? | not stated | It is not stated on the document. (not found) | ok |

## sample2_delhi.png

| Field | Expected | Got | Result |
|---|---|---|---|
| full_name | PRIYA SHARMA | PRIYA SHARMA | ok |
| guardian_name | RAJESH SHARMA | RAJESH SHARMA | ok |
| licence_number | DL-0420110005678 | DL-0420110005678 | ok |
| date_of_birth | 1992-03-25 | 1992-03-25 | ok |
| date_of_issue | 2018-04-10 | 2018-04-10 | ok |
| date_of_expiry | 2038-04-09 | 2038-04-09 | ok |
| address | H No. 18, Pocket B-3, Mayur Vihar Phase 1, New Delhi - 110091 | H No. 18, Pocket B-3, Mayur Vihar Phase 1, New Delhi - 110091 | ok |
| issuing_authority | Transport Department, Delhi | Transport Department, Delhi | ok |
| blood_group | A+ | A+ | ok |
| restrictions | - | - | ok |
| class[LMV].code | LMV | LMV | ok |
| class[LMV].issue_date | - | - | ok |
| class[LMV].valid_till | - | - | ok |
| class[LMV].note | NT | NT | ok |
| class[MCWG].code | MCWG | MCWG | ok |
| class[MCWG].issue_date | - | - | ok |
| class[MCWG].valid_till | - | - | ok |
| class[MCWG].note | NT | NT | ok |

### Q&A: sample2_delhi.png

| Question | Expected | Answer | Result |
|---|---|---|---|
| What is the licence expiry date? | answer | The licence expiry date (Valid Till) is 09-04-2038. (found) | ok |
| What vehicles is this person authorised to drive? | answer | The holder is authorised to drive LMV, MCWG. (found) | ok |
| What is the licence number? | answer | The driving licence number is DL-0420110005678. (found) | ok |
| What is the holder's date of birth? | answer | The date of birth is 25-03-1992. (found) | ok |
| What is the blood group? | answer | The blood group is A+. (found) | ok |
| Which authority issued it? | answer | The licence was issued by the Transport Department, Delhi. (found) | ok |
| What restrictions apply to this licence? | not stated | Restrictions are not stated on the document. (not found) | ok |
| What is the holder's nationality? | not stated | The nationality is not stated on the document. (not found) | ok |
| What is the holder's email address? | not stated | The email address is not stated on the document. (not found) | ok |
| What is the holder's eye colour? | not stated | The holder's eye colour is not stated on the document. (not found) | ok |
