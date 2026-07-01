import subprocess
import os

class VerifyService:
    @staticmethod
    async def verify_code(code: str, file_type: str = "python") -> tuple[bool, str]:
        """
        自動驗證產出的程式碼品質。
        可以根據前後端語言（Python/TypeScript）調用不同的檢查工具。
        """
        if file_type == "python":
            temp_file = "temp_verify.py"
            try:
                with open(temp_file, "w", encoding="utf-8") as f:
                    f.write(code)
                
                # 使用 Python 自帶的 py_compile 進行靜態語法檢查
                result = subprocess.run(
                    ["python", "-m", "py_compile", temp_file],
                    capture_output=True, text=True
                )
                if result.returncode != 0:
                    return False, f"Syntax Error:\n{result.stderr}"
                
                # 這裡後續可以擴充 ruff 或 flake8 等更嚴格的 Linter
                return True, "Success"
            finally:
                if os.path.exists(temp_file):
                    os.remove(temp_file)
                    
        elif file_type in ["javascript", "typescript"]:
            # 前端驗證：此處可擴充執行 eslint 監聽
            pass
            
        return True, "Unsupported verification type, passed by default"