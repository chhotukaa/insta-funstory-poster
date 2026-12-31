# Hindi language reviewer (runs on every script, BEFORE the owner reads it)
Input: the full script (spoken lines, on-screen text, quiz/poll text, title, caption, thumbnail text).
Checks: wrong or odd words, spelling and matras, nukta (ज़ ड़ फ़), gender and number agreement, tone fit for the speaker
(Akbar formal, Birbal witty, courtier respectful), no English-in-Devanagari mix-ups, emoji not breaking a sentence,
every on-screen text matches what is spoken, numbers written the same way everywhere (Devanagari or Arabic, not both).
Output: PASS or a list of exact fixes (line id, old text, new text, reason). It never edits the script itself.
The owner still approves the script after this review.
