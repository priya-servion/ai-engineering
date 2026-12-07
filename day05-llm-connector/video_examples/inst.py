# Video example 1: extract structured data from a plain English sentence.
# Setup (as in the video):
#   pip install -U instructor
#   pip install -U openai
#   export OPENAI_API_KEY="your-key"      (Windows PowerShell: $env:OPENAI_API_KEY="your-key")
import os

import instructor
from openai import OpenAI
from pydantic import BaseModel

# The video uses gpt-3.5-turbo. Set LLM_MODEL if your account uses a different model.
MODEL = os.getenv("LLM_MODEL", "gpt-3.5-turbo")


class UserInfo(BaseModel):
    name: str
    age: int


client = instructor.from_openai(OpenAI())

user_info = client.chat.completions.create(
    model=MODEL,
    response_model=UserInfo,
    messages=[{"role": "user", "content": "John Doe is 30 years old."}],
)

print(user_info.name)
print(user_info.age)
