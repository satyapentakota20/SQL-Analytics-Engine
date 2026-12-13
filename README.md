\# SQL Analytics Agent (NLSAA)



An offline, local-first natural-language SQL and spreadsheet analytics desktop application for Windows. Query Excel workbooks (`.xlsx`) and SQLite databases in plain English with read-only AST query validation, grounded summaries, and interactive visualizations—without sending data to the cloud.



\---



\## Key Features



\- \*\*100% Local \& Private:\*\* Runs entirely on your machine using local LLM inference via Ollama—no API keys, cloud servers, or external data uploads.

\- \*\*Smart Excel Ingestion:\*\* Automatically detects real header rows, strips title banners and summary rows, normalizes SQL identifiers, and coerces numeric columns from multi-sheet `.xlsx` workbooks.

\- \*\*Strict Read-Only Security:\*\* Every generated query passes through a `SQLGlot` Abstract Syntax Tree (AST) validator enforcing single-statement `SELECT` queries and executes over read-only SQLite URI connections (`?mode=ro`).

\- \*\*Interactive Workspace \& Graphs:\*\*

&#x20; - Collapsible \*\*Data \& Model\*\* sidebar and \*\*Database Preview\*\* table (defaulting to 5 rows × 5 columns with adjustable row, column, and table controls).

&#x20; - Grounded natural-language findings, inspectable result tables, and generated SQL queries.

&#x20; - Interactive \*\*Graph\*\* view supporting `bar` and `line` charts with customizable fields and `linear` / `log` axis scales.

\- \*\*Commercial-Style Windows Installer (`NLSAA-Setup.exe`):\*\*

&#x20; - Wizard-based installation with automatic RAM-tier selection (`<= 16 GB` vs. `> 16 GB`) to configure the right local model automatically.

&#x20; - Zero-terminal desktop launch (`NLSAA.exe`) with automatic process cleanup when the browser tab is closed.



\---



\## Project Architecture



```text

sql-analytics-agent/

├── .gitignore

├── LICENSE

├── README.md

├── requirements.txt

├── src/

│   └── nlsaa/

│       ├── \_\_init\_\_.py

│       ├── app.py           # Streamlit UI, session management, database preview \& graph controls

│       ├── charts.py        # Dynamic Plotly bar/line visualization builder

│       ├── graph\_agent.py   # LangGraph workflow for SQL generation, execution \& summarization

│       ├── ingestion.py     # Excel-to-SQLite normalization, header scoring \& schema extraction

│       ├── launcher.py      # Desktop entry point, Ollama/Streamlit orchestration \& tab-close cleanup

│       ├── paths.py         # OS-native %LOCALAPPDATA%\\NLSAA workspace \& config paths

│       └── validator.py     # SQLGlot AST-based read-only SQL security validator

└── installer/

&#x20;   └── nlsaa\_setup.iss      # Inno Setup script with RAM-tier auto-configuration



