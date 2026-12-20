import os
from copy import deepcopy

class ModelRouter:
    def route(self, packet):
        if packet.get('contract_version') != '3.0':
            raise ValueError('Expected contract version 3.0')
        units = packet.get('compression_units', [])
        if not 1 <= len(units) <= 100:
            raise ValueError('Expected 1 to 100 units')
        ids = [u['unit_id'] for u in units]
        if len(set(ids)) != len(ids):
            raise ValueError('Duplicate unit IDs')
        result = deepcopy(packet)
        for unit in result['compression_units']:
            types = unit.get('output_types') or unit.get('output_type')
            if isinstance(types, str):
                types = [types]
            if not types or not set(types) <= {'code','text','image','chart','diagram'}:
                raise ValueError('Missing or unsupported output types')
            if not unit['prompt'].strip():
                raise ValueError('Empty prompt')
            if 'image' in types and len(set(types)) > 1:

                if unit.get('input_images'):
                    raise ValueError('Mixed generation with visual input is not supported yet')

                other_types = set(types) - {'image'}

                if other_types & {'code', 'diagram'}:
                    provider = 'groq'
                    model = os.getenv('CODE_MODEL', 'openai/gpt-oss-120b')
                else:
                    provider = 'gemini'
                    model = os.getenv('TEXT_MODEL', 'gemini-3.5-flash-lite')

                unit['route'] = {
                    'provider': provider,
                    'model': model,
                    'execution': 'sequential',
                    'image_route': {
                        'provider': 'cloudflare',
                        'model': os.getenv(
                            'IMAGE_MODEL',
                            '@cf/black-forest-labs/flux-1-schnell'
                        )
                    }
                }

                continue
            if unit.get('input_images'):
                if 'image' in types:
                    raise ValueError(
                        'Visual input editing is not supported by this route'
                    )
                provider = 'gemini'
                model = os.getenv(
                    'VISION_MODEL', 'gemini-2.5-flash'
                )
            elif 'image' in types:
                provider, model = 'cloudflare', os.getenv('IMAGE_MODEL','@cf/black-forest-labs/flux-1-schnell')
            elif 'code' in types or 'diagram' in types:
                provider, model = 'groq', os.getenv('CODE_MODEL','openai/gpt-oss-120b')
            else:
                provider, model = 'gemini', os.getenv('TEXT_MODEL','gemini-3.5-flash-lite')
            unit['route'] = {'provider':provider,'model':model}
        return result
