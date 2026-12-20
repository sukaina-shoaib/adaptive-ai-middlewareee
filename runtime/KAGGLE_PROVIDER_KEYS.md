# Kaggle provider credentials for Askly

The model router chooses the provider based on the output and whether an input image is attached. Text explanations of uploaded images use Gemini, which requires `GEMINI_API_KEY` in both the gateway and parallel dispatch service environments. Groq's key alone does not satisfy this route. Other workflows can require `GROQ_API_KEY` or the Cloudflare keys.

**Keep all credentials in Kaggle Secrets, not in GitHub.** In the notebook, add a secret named `GEMINI_API_KEY`, grant notebook access, then run the following cell *before starting or restarting* the gateway and dispatch services:

```python
import os
from kaggle_secrets import UserSecretsClient

key = UserSecretsClient().get_secret("GEMINI_API_KEY")
if not key:
    raise RuntimeError("Add GEMINI_API_KEY under Kaggle > Add-ons > Secrets")

# The existing notebook launcher passes the `env` dict to child services.
env["GEMINI_API_KEY"] = key
os.environ["GEMINI_API_KEY"] = key
print("Gemini credential loaded into service environment (value hidden).")
```

Restart **parallel_dispatch** (port 8004) and **full_gateway** (port 7860) using the notebook's existing `start_service(...)` calls. Restarting SDTC (8002), the intent service (8001), or the router (8003) is not necessary for this credential change. A running process will **not** inherit credentials added after it was launched.

A successful `/v1/health` response from SDTC alone does not prove the Gemini key works: retry a request with an attached image. Do not log or display the key. Credentials set only in a Kaggle session will need to be loaded again when the session restarts.
