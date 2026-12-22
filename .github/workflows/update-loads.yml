name: Save exit loads

on:
  workflow_dispatch:

permissions:
  contents: write

jobs:
  loads:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install AMFI client
        run: pip install amfipy
      - name: Save exit loads from AMFI
        run: python scripts/update_loads.py
      - name: Commit if the data changed
        run: |
          git config user.name "mf-desk-bot"
          git config user.email "mf-desk-bot@users.noreply.github.com"
          git add data/loads.json
          git diff --cached --quiet || git commit -m "Update exit loads"
          git push
