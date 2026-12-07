# Video example 2: no data in the prompt - the model makes up a user,
# and instructor still returns our own User class with the right types.
import os

import instructor
from openai import OpenAI
from pydantic import BaseModel

MODEL = os.getenv("LLM_MODEL", "gpt-3.5-turbo")


class User(BaseModel):
    name: str
    age: int


client = instructor.from_openai(OpenAI())

user = client.chat.completions.create(
    model=MODEL,
    response_model=User,
    messages=[{"role": "user", "content": "Create a user"}],
)

print(type(user))
print(user)
