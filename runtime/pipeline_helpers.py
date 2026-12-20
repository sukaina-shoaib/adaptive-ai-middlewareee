"""Small helpers used by the Askly gateway.

These functions do not start any web services. Keep input validation,
context selection rules, and image compression behavior unchanged.
"""
from packet_boundary import BoundaryError, prepare_dispatch, confirmed_output_packet

# Configure context selection for uploaded documents and earlier messages.
def install_context_reference_v113(coordinator):
    import re
    import json
    from context_manager_v8 import ConversationMemory
    from context_manager_v8.v6_core import RESET_FULL, EXCLUDE_DOC, EXCLUDE_MSG
    original_select = coordinator.select

    def select(c):
        decision = original_select(c)
        prompt = c.processed.get('text', '')
        if RESET_FULL.search(prompt) or EXCLUDE_DOC.search(prompt) or EXCLUDE_MSG.search(prompt):
            return decision
        if decision.get('status') != 'independent':
            return decision
        reference = re.search('\\b(?:from|in|based on|according to)\\s+(?:the\\s+)?(?:above|previous|earlier)\\b', prompt, re.I)
        if not reference:
            return decision
        rows = [row for row in coordinator.rows(c) if row[4].strip() and (not row[6])]
        if not rows:
            return decision
        memory = ConversationMemory(coordinator.models, c.chat_id or c.session_id)
        for row in rows:
            sid, kind, filename, question, content, parents, error = row
            if kind == 'document':
                memory.add_document(sid, filename, content)
            else:
                memory.add_turn(sid, question, content, json.loads(parents))
        documents = [row for row in rows if row[1] == 'document']
        messages = [row for row in rows if row[1] == 'message']
        explicit_document = re.search('\\b(image|screen|screenshot|document|file|pdf|slide)\\b', prompt, re.I)
        selected = []
        if explicit_document and documents:
            selected = [documents[-1][0]]
        elif messages:
            latest = messages[-1]
            selected = [latest[0]]
            document_ids = {row[0] for row in documents}
            selected.extend((sid for sid in json.loads(latest[5]) if sid in document_ids))
        elif documents:
            selected = [documents[-1][0]]
        if not selected:
            return decision
        result = coordinator.selector.select(memory, prompt, selected)
        result['source_types'] = {row[0]: row[1] for row in rows if row[0] in result.get('selected', [])}
        print('V113 context:', result.get('status'), result.get('source_types'), flush=True)
        return result
    coordinator.select = select

def install_source_metadata_v112(coordinator):
    original_select = coordinator.select

    def select(c):
        decision = original_select(c)
        source_types = {row[0]: row[1] for row in coordinator.rows(c)}
        for item in decision.get('payload', []):
            item_id = item.get('item_id')
            kind = item.get('kind')
            if item_id and kind in ('document', 'message'):
                source_types[item_id] = kind
        decision['source_types'] = {item_id: source_types[item_id] for item_id in decision.get('selected', []) if item_id in source_types}
        return decision
    coordinator.select = select

# Validate selected response styles and preserve the Natural/Default prompt.
def normalize_styles_v104(styles):
    values = list(dict.fromkeys((s.strip().lower() for s in styles)))
    if 'default' in values and len(values) != 1:
        raise ValueError('Default must be selected alone. Choose Default or other response styles.')
    return values

def preserve_default_prompt_v104(packet, styles, prompt):
    """Keep the confirmed wording when the planner emits one executable group."""
    if styles != ['default']:
        return ''
    units = packet['compression_units']
    if len(units) == 1:
        if not isinstance(prompt, str) or not prompt.strip():
            raise BoundaryError('The confirmed prompt is empty')
        units[0]['prompt'] = prompt
        return ''
    return 'Default: multiple task groups require separate scoped prompts.'

def guard_spelling_v106(original, proposed, known=None):
    """Protect real words; treat suggestions as opt-in, never rewrite silently."""
    import re
    if not original or not proposed or original == proposed:
        return proposed if not original else original
    try:
        if known is None:
            from nltk.corpus import wordnet
            known = lambda word: bool(wordnet.synsets(word.casefold()))
        pattern = '\\b[^\\W\\d_]+\\b'
        left = list(re.finditer(pattern, original))
        right = list(re.finditer(pattern, proposed))
        if len(left) != len(right):
            return original
        nonwords = lambda text: re.sub(pattern, '#', text)
        if nonwords(original) != nonwords(proposed):
            return original
        edits = []
        for a, b in zip(left, right):
            old, new = (a.group(), b.group())
            if old == new:
                continue
            if not old.islower() or not new.islower():
                continue
            if known(old) or not known(new):
                continue
            edits.append((a.start(), a.end(), new))
        result = original
        for a, b, new in reversed(edits):
            result = result[:a] + new + result[b:]
        return result
    except Exception:
        return original

# Optional visual input optimization; dimensions are never changed unless
# ASKLY_VISUAL_RESIZE=1 is explicitly enabled by the application.
def compress_visual_input(raw, mime):
    import os
    import math
    from PIL import Image
    from io import BytesIO

    with Image.open(BytesIO(raw)) as im:
        im.load()

        width, height = im.size
        original = raw

        audit = {
            "original_bytes": len(raw),
            "compressed_bytes": len(raw),
            "original_dimensions": [width, height],
            "compressed_dimensions": [width, height],
            "method": "original",
            "pixel_exact": True
        }

        if (
            getattr(im, "n_frames", 1) == 1
            and not im.getexif()
            and not im.info.get("icc_profile")
        ):
            if mime == "image/png":
                buffer = BytesIO()

                im.save(
                    buffer,
                    format="PNG",
                    optimize=True
                )

                proposed = buffer.getvalue()

                with Image.open(BytesIO(proposed)) as check:
                    exact = (
                        check.convert("RGBA").tobytes()
                        == im.convert("RGBA").tobytes()
                    )

                if exact and len(proposed) < len(raw):
                    raw = proposed
                    audit["method"] = "lossless_png"

            if (
                os.getenv("ASKLY_VISUAL_RESIZE", "0") == "1"
                and max(width, height) > 1536
            ):
                candidate = im.copy()

                candidate.thumbnail(
                    (1536, 1536),
                    Image.Resampling.LANCZOS
                )

                buffer = BytesIO()

                if mime == "image/jpeg":
                    candidate.convert("RGB").save(
                        buffer,
                        format="JPEG",
                        quality=92,
                        optimize=True
                    )
                else:
                    candidate.save(buffer, format="PNG")

                proposed = buffer.getvalue()

                if len(proposed) < len(raw):
                    raw = proposed

                    if mime != "image/jpeg":
                        mime = "image/png"

                    audit["method"] = "adaptive_resize"
                    audit["pixel_exact"] = False

                    audit["compressed_dimensions"] = list(
                        candidate.size
                    )

        audit["compressed_bytes"] = len(raw)

        w2, h2 = audit["compressed_dimensions"]

        audit["estimated_patches_before"] = (
            math.ceil(width / 32)
            * math.ceil(height / 32)
        )

        audit["estimated_patches_after"] = (
            math.ceil(w2 / 32)
            * math.ceil(h2 / 32)
        )

        return raw, mime, audit


# Document extraction: preserve original media and append OCR only when accepted.
# These functions are kept together because extract_document_v97 calls
# extract_document_before_ocr_v122.
from pathlib import Path
from io import BytesIO
from PIL import Image
import httpx

async def extract_document_before_ocr_v122(filename, raw):
    """Extract canonical document text once, before SDTC measures compression."""
    import asyncio, re
    from context_manager_v8.extract import extract_text, MAX_CHARS
    ext = Path(filename).suffix.lower()
    media = {'.pdf', '.docx', '.pptx', '.png', '.jpg', '.jpeg', '.webp', '.tif', '.tiff', '.bmp', '.gif'}
    if not raw or len(raw) > 50 * 1024 ** 2:
        raise ValueError('Empty file or file exceeds 50 MiB')
    if ext in {'.png', '.jpg', '.jpeg', '.webp',
               '.tif', '.tiff', '.bmp', '.gif'}:
        import hashlib
        with Image.open(BytesIO(raw)) as im:
            im.verify()
        return (
            '[Visual attachment: ' + Path(filename).name
            + '; image reference: '
            + hashlib.sha256(raw).hexdigest()
            + '. Actual image supplied during execution.]'
        )
    if ext not in media:
        return await asyncio.to_thread(extract_text, filename, raw)
    async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=5), trust_env=False) as client:
        response = await client.post('http://127.0.0.1:8002/v1/extract/context', files={'file': (Path(filename).name, raw, 'application/octet-stream')})
        response.raise_for_status()
        result = response.json()
    value = result.get('text', '')
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_CHARS:
        raise ValueError('No usable extracted text or document exceeds extraction limit')
    body = re.sub('!\\[[^\\]]*\\]\\([^\\n]*?\\)', '', value)
    body = re.sub('(?m)^#{1,6}[^\\n]*$', '', body)
    body = re.sub('(?m)^> OCR transcription[^\\n]*$', '', body)
    if len(re.findall('[^\\W\\d_]+', body)) < 5:
        raise ValueError('No substantive text extracted')
    note = '[Extraction note: OCR transcription, where present, is unverified; original visual content is authoritative.]\n\n'
    return note + value if result.get('warnings') or '> OCR transcription' in value else value


async def extract_document_v97(filename, raw):

    import asyncio
    import io
    from pathlib import Path

    original = await extract_document_before_ocr_v122(
        filename, raw
    )

    image_extensions = {
        ".png", ".jpg", ".jpeg",
        ".webp", ".bmp", ".tiff", ".tif"
    }

    if Path(filename).suffix.lower() not in image_extensions:
        return original

    try:

        from PIL import Image

        from token_compression_layer.askly_layer.ocr_quality import (
            read_image
        )

        from token_compression_layer.askly_layer.ocr_health import (
            ocr_status
        )

        status = ocr_status()

        if not status.get("available"):

            print("ASKLY_OCR_UNAVAILABLE", status)

            return original

        def recognize():

            with Image.open(io.BytesIO(raw)) as image:

                image.load()

                return read_image(
                    image,
                    fast=True
                )

        reading = await asyncio.to_thread(recognize)

        print(
            "ASKLY_OCR_RESULT",
            {
                "filename": filename,
                "accepted": reading.accepted,
                "confidence": reading.confidence,
                "words": reading.word_count,
                "possible_code": reading.possible_code
            },
            flush=True
        )

        if not reading.accepted:
            return original

        if reading.word_count < 3:
            return original

        if not reading.text.strip():
            return original

        label = (
            "OCR transcript; preserve code and numerical values"
            if reading.possible_code
            else "OCR transcript"
        )

        if not isinstance(original, str):
            return original

        return (
            original
            + "\n\n[" + label + "]\n"
            + reading.text
        )

    except Exception as error:

        print(
            "ASKLY_OCR_ERROR",
            type(error).__name__,
            str(error),
            flush=True
        )

        return original



def prepare_confirmed_packet(c):
    """Prepare a PE packet for compression without changing the user's choices.

    1. Add current source references to an explanation request.
    2. Convert task dependencies and attach the selected source material.
    3. Check output types and preserve the Default/Natural prompt.
    4. Remove full source objects from the small context field sent onward.

    The input request context may contain private document text, so it is not logged.
    """
    packet = c.result['compression_input']
    if c.context_decision.get('payload') and c.selection.get('selected_output_types') == ['text'] and (len(packet['compression_units']) == 1):
        unit = packet['compression_units'][0]

        selected_sources = c.context_decision.get('payload', [])

        image_extensions = {
            '.jpg', '.jpeg', '.png', '.webp',
            '.bmp', '.gif', '.tif', '.tiff'
        }

        only_visual = (
            bool(selected_sources)
            and all(
                Path(item.get('filename', '')).suffix.lower()
                in image_extensions
                for item in selected_sources
            )
        )


        if only_visual:
            styles = c.selection.get('styles', [])

            if styles == ['default']:
                unit['prompt'] = c.processed.get('text', '')
            else:
                optimized_prompt = str(
                    unit.get('prompt', '')
                ).strip()

                if not optimized_prompt:
                    optimized_prompt = c.processed.get('text', '')

                unit['prompt'] = optimized_prompt
                unit['prompt'] += '\nUse the attached image as visual input.'
        else:
            optimized_prompt = str(unit.get('prompt', '')).strip()
            if not optimized_prompt:
                optimized_prompt = c.processed.get('text', '')
            unit['prompt'] = optimized_prompt
        unit['context'] = {item['item_id']: {} for item in c.context_decision['payload']}
    packet = prepare_dispatch(packet, c.context_decision)
    packet = confirmed_output_packet(packet, c.selection, c.context_decision, c.processed['text'])
    default_notice = preserve_default_prompt_v104(packet, c.selection.get('styles', []), c.processed['text'])
    for unit in packet['compression_units']:
        unit['context'] = {key: {} for key in unit.get('context', {})}
    return packet, default_notice

def public_progress_summary(progress):
    """Return only safe processing indicators for the polling endpoint.

    The internal progress object may hold uploaded document text and full
    optimized/compressed prompts. The browser progress card needs only the
    current stage and whether each step has produced a result.
    """
    if not isinstance(progress, dict):
        return {}

    # Stage names are set by the gateway itself, not supplied by the user.
    allowed_stages = {
        'Prompt Engineering completed',
        'SDTC completed',
        'Generating final responses',
    }
    stage = progress.get('stage')
    if stage not in allowed_stages:
        return {}

    result = {'stage': stage}
    for name in ('optimized', 'metrics', 'routes'):
        if isinstance(progress.get(name), list):
            # Stage flags do not carry the underlying raw packets.
            result[name] = []

    # Only the original user request is previewed, not the optimized prompt.
    # Source-material payloads remain private to the backend and final view.
    preview = progress.get('request_preview')
    if isinstance(preview, str):
        result['request_preview'] = preview[:300]

    # Numerical compression metrics are useful in the live frontend.
    # No source text, AST references or raw prompts are returned.
    rows = progress.get('metrics')
    numeric_keys = (
        'before', 'after', 'prompt_before', 'prompt_after',
        'document_before', 'document_after', 'before_bytes', 'after_bytes'
    )
    if isinstance(rows, list):
        totals = {key: 0 for key in numeric_keys}
        for row in rows[:100]:
            if not isinstance(row, dict):
                continue
            for key in numeric_keys:
                val = row.get(key, 0)
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    if 0 <= val < 1000000000000:
                        totals[key] += int(val)
        result['totals'] = totals

    # Provider/model names only: no prompts or dispatch packet content.
    routes = progress.get('routes')
    if isinstance(routes, list):
        public_routes = []
        for item in routes[:20]:
            if not isinstance(item, dict):
                continue
            route = item.get('route')
            if not isinstance(route, dict):
                continue
            provider = route.get('provider')
            model = route.get('model')
            if all(isinstance(x, str) and
                   0 < len(x) <= 100 and
                   all(c.isalnum() or c in '-_./:' for c in x)
                   for x in (provider, model)):
                public_routes.append({'provider': provider, 'model': model})
        result['route_labels'] = public_routes

    return result
