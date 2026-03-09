# HR Goal Copilot — Render-ready package

## What is included
- app.py
- requirements.txt
- render.yaml
- .python-version
- data folder with all CSVs

## How to deploy on Render
1. Replace all files in your local project folder with the contents of this package.
2. Push the full folder to GitHub.
3. In Render, connect the GitHub repo.
4. Add `GEMINI_API_KEY` as an environment variable.
5. Deploy.

## Notes
- The app uses robust file paths based on the app location.
- Streamlit is configured for Render with `--server.address 0.0.0.0 --server.port $PORT`.
- The Google GenAI SDK is used with `gemini-2.5-flash` by default.

## Suggested prompts
- Suggest 3 goals aligned to my manager priorities.
- Make them SMART.
- Make goal 2 more strategic.
- Show how these align to enterprise strategy.
