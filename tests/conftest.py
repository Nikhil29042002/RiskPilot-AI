import os
os.environ["DATABASE_URL"] = os.getenv("RISK_TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ["AUTO_CREATE_TABLES"] = "true"
os.environ["API_KEY"] = ""
os.environ["APPROVAL_KEY"] = ""
os.environ["GROQ_API_KEY"] = ""
