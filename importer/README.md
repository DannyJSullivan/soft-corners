# Checklist importer

Turns a saved checklist page into a set sheet, the text file the app imports.
The code copies the card lines. The AI only labels the sections, so it can't drop or misspell a card.

1. Open the checklist page and save it as HTML (File > Save Page As).
2. `python checklist_tool.py prompt page.html > prompt.txt`, then paste prompt.txt into any AI chat.
3. Save its answer as answer.json.
4. `python checklist_tool.py build page.html answer.json --source <address> > sheet.txt`
5. Fix anything it lists in sheet.txt, then run `python checklist_tool.py check sheet.txt`.

`python checklist_tool.py auto page.html --source <address> > sheet.txt` does steps 2 to 4 in one go.
It needs `pip install anthropic` and your own Claude API key in ANTHROPIC_API_KEY. The rest needs only Python 3.10 or later.

What it checks:
- each set has the number of cards the page states
- every print run and parallel name in the AI's answer is on the page
- no section with cards was left out, and skipped sections don't hold cards found nowhere else
- the page's own team lists contain no card the sheet is missing
- duplicate card numbers and parallels, print runs of 0, and names that differ by a letter or two

The 2025 Topps Pro Debut example is kept outside this repo, because card data is not covered by its license. Run the tests with `pytest`.
In the app, these files become the `importer` package behind the admin import page.
