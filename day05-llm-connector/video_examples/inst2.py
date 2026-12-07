# Video example 3: ask for several objects at once with Iterable[User]
# and loop over them.
import os
from typing import Iterable

import instructor
from openai import OpenAI
from pydantic import BaseModel

MODEL = os.getenv("LLM_MODEL", "gpt-3.5-turbo")


class User(BaseModel):
    name: str
    age: int


client = instructor.from_openai(OpenAI())

users = client.chat.completions.create(
    model=MODEL,
    response_model=Iterable[User],
    messages=[
        {
            "role": "user",
            "content": "Create 2 users with Mexican names and keep the ages between 30 to 50",
        }
    ],
)

for user in users:
    print(user)
