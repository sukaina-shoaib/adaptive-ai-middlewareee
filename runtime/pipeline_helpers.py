"""Small helpers used by the Askly gateway.

These functions do not start any web services. Keep input validation,
context selection rules, and image compression behavior unchanged.
"""
from packet_boundary import BoundaryError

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
