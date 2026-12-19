
import os
import base64
import requests


class VisualTokenCounter:

    def __init__(self):

        self.api_key = os.getenv("GEMINI_API_KEY")

        if not self.api_key:
            raise RuntimeError("Gemini API key unavailable")

    def count(self, raw, mime_type, model):

        model = model.removeprefix("models/")

        url = (
            "https://generativelanguage.googleapis.com/"
            f"v1beta/models/{model}:countTokens"
        )

        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "inline_data": {
                                "mime_type": mime_type,
                                "data": base64.b64encode(
                                    raw
                                ).decode("ascii")
                            }
                        }
                    ]
                }
            ]
        }

        response = requests.post(
            url,
            headers={
                "x-goog-api-key": self.api_key
            },
            json=payload,
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        return int(result["totalTokens"])
