from pydantic import BaseModel


class TaskRequest(BaseModel):
    prompt: str
    file_type: str = "python"


class TaskResponse(BaseModel):
    status: str
    dispatcher: str
    code: str
