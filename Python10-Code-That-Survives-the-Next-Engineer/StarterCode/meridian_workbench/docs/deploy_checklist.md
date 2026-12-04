# Deploy checklist: the operator view

Before you press Deploy:

- [ ] `python -m pytest -q`, `mypy`, and `ruff check .` all pass
- [ ] `git status` does not list `.env` or `.streamlit/secrets.toml`
- [ ] `sample_output/` holds one finished batch and `evaluation_report.json`
- [ ] The app starts locally: `ALLOW_NO_PASSWORD=1 streamlit run app/streamlit_app.py` (PowerShell: set `$env:ALLOW_NO_PASSWORD = "1"` first)
- [ ] `app/requirements.txt` lists only what the app imports (streamlit, python-dotenv, pydantic)
- [ ] The Security readout says what the screen shows and what it hides
- [ ] The app has no API key and makes no model call

After you deploy:

- [ ] Open the public link in a private window and check the password prompt
- [ ] Check that no personal text is visible on any tab
- [ ] Write the link, the owner and the rollback step in the readout
