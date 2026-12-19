import os
import base64
import httpx
import asyncio

class ModelAdapters:
    async def generate(self, route, prompt, images=None):
        models=[route['model']]
        fallback=os.getenv('ASKLY_GEMINI_FALLBACK','gemini-2.5-flash')
        if route['provider']=='gemini' and fallback and fallback not in models:
            models.append(fallback)
        if route['provider']=='gemini':
            for model in ('gemini-flash-lite-latest',):
                if model not in models:
                    models.append(model)
        for index, model in enumerate(models):
            for attempt in range(2):
                try:
                    result=await self._generate_once({**route,'model':model},prompt,images)
                    result['actual_model']=model
                    return result
                except httpx.HTTPStatusError as error:
                    if error.response.status_code==404 and route['provider']=='gemini':
                        if index==len(models)-1: raise
                        break
                    if error.response.status_code not in (429,500,502,503,504): raise
                    if attempt==0: await asyncio.sleep(2)
                    elif index==len(models)-1: raise

    async def _generate_once(self, route, prompt, images=None):
        provider, model = route['provider'], route['model']
        async with httpx.AsyncClient(timeout=120) as client:
            if provider == 'groq':
                response = await client.post('https://api.groq.com/openai/v1/chat/completions', headers={'Authorization':'Bearer '+os.environ['GROQ_API_KEY']}, json={'model':model,'messages':[{'role':'user','content':prompt}],'temperature':0.2,'max_completion_tokens':2048})
                response.raise_for_status()
                data = response.json()
                return {'text':data['choices'][0]['message']['content'],'usage':data.get('usage',{})}
            if provider == 'gemini':

                media_resolution = os.getenv(
                    "ASKLY_MEDIA_RESOLUTION", ""
                )

                supported_models = {
                    name.strip()
                    for name in os.getenv(
                        "ASKLY_MEDIA_RESOLUTION_MODELS", ""
                    ).split(",")
                    if name.strip()
                }

                parts = [{'text': prompt}]


                for image in images or []:
                    parts.append({
                        'inline_data': {
                            'mime_type': image['mime_type'],
                            'data': image['data']
                        }
                    })
                payload = {
                    'contents': [{'parts': parts}],
                    'generationConfig': {
                        'temperature': 0.2,
                        'maxOutputTokens': 2048
                    }
                }

                use_resolution = (
                    bool(images)
                    and model in supported_models
                    and media_resolution in {
                        "MEDIA_RESOLUTION_LOW",
                        "MEDIA_RESOLUTION_MEDIUM",
                        "MEDIA_RESOLUTION_HIGH"
                    }
                    and all(
                        image.get("avc_compressed", False)
                        for image in images
                    )
                )

                if use_resolution:

                    payload["generationConfig"][
                        "mediaResolution"
                    ] = media_resolution

                url = (
                    "https://generativelanguage.googleapis.com/"
                    f"v1beta/models/{model}:generateContent"
                )

                headers = {
                    "x-goog-api-key":
                        os.environ["GEMINI_API_KEY"]
                }

                response = await client.post(
                    url,
                    headers=headers,
                    json=payload
                )

                if use_resolution and response.status_code == 400:

                    payload["generationConfig"].pop(
                        "mediaResolution", None
                    )

                    response = await client.post(
                        url,
                        headers=headers,
                        json=payload
                    )

                response.raise_for_status()
                data = response.json()
                return {'text':''.join(p.get('text','') for p in data['candidates'][0]['content']['parts'] if not p.get('thought')),'usage':data.get('usageMetadata',{})}
            if provider == 'cloudflare':
                account = os.environ['CLOUDFLARE_ACCOUNT_ID']
                response = await client.post(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}',headers={'Authorization':'Bearer '+os.environ['CLOUDFLARE_API_TOKEN']},json={'prompt':prompt,'steps':4})
                response.raise_for_status()
                if response.headers.get('content-type','').startswith('image/'):
                    image = base64.b64encode(response.content).decode()
                else:
                    image = response.json()['result']['image']
                return {'image_base64':image,'usage':{}}
            raise ValueError('Unknown provider')
