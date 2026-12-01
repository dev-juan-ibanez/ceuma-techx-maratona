import os
import tempfile

# Precisa vir ANTES de qualquer import de `app` (o engine é criado na importação).
_db = os.path.join(tempfile.mkdtemp(), "teste.db")
os.environ.setdefault("JWT_SECRET", "test-secret-test-secret-test-secret-123456")
os.environ["DATABASE_URL"] = f"sqlite:///{_db}"
os.environ.pop("JUDGE_URL", None)
os.environ.setdefault("JUDGE_TOKEN", "test-judge-token-test-judge-token-1234567")
