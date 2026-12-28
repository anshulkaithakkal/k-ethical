"""A stand-in for the AI model."""


class FakeModel:
    """Picks passages as told. Its second check agrees, or gives the reply in `check`."""

    def __init__(self, reply, check=None, full=None):
        self.reply, self.check, self.full, self.prompts = reply, check, full, []

    def complete(self, system, user, schema):
        if isinstance(self.reply, Exception):
            raise self.reply
        if "answers" in schema["properties"]:
            text = user.split("\n")[1]
            return self.check or {"words": text[:12], "answers": True}
        if "question" in schema["properties"]:
            return {"question": self.full}
        self.prompts.append(user)
        return self.reply
