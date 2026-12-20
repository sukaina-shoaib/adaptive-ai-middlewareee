"""Validate packets and translate task dependencies between pipeline layers."""
from copy import deepcopy
from pathlib import Path

class BoundaryError(ValueError):
    pass

def prepare_dispatch(packet, context_decision):
    """Translate only the *boundary*: internal job dependencies -> group IDs.

    Add selected source text to the executable prompts using the existing PE
    per-group context references. Do not leak unrelated or unreferenced history.
    """
    if packet.get('contract_version') != '3.0':
        raise BoundaryError('Expected PE/SDTC packet contract 3.0')
    result = deepcopy(packet)
    units = result['compression_units']
    group_ids = {u['unit_id'] for u in units}
    if not units or len(group_ids) != len(units):
        raise BoundaryError('Empty or duplicate compression units')
    job_group = {}
    for u in units:
        for job in u.get('job_ids', []):
            if job in job_group:
                raise BoundaryError('Duplicate job membership')
            job_group[job] = u['unit_id']
    selected = {p['item_id']: p for p in context_decision.get('payload', [])}
    if set(selected) != set(context_decision.get('selected', [])):
        raise BoundaryError('Context selection payload mismatch')
    used = set()
    for u in units:
        uid = u['unit_id']
        dependencies = u.get('dependencies', [])
        group_deps = list(u.get('depends_on', []))
        if isinstance(dependencies, dict):
            u['job_dependencies'] = deepcopy(dependencies)
            for job, parents in dependencies.items():
                if job_group.get(job) != uid or not isinstance(parents, list):
                    raise BoundaryError('Invalid PE dependency metadata')
                for parent in parents:
                    if parent not in job_group:
                        raise BoundaryError('Unknown PE dependency')
                    other = job_group[parent]
                    if other != uid and other not in group_deps:
                        group_deps.append(other)
        elif isinstance(dependencies, list):
            group_deps.extend(dependencies)
        else:
            raise BoundaryError('Invalid group dependencies')
        if uid in group_deps or not set(group_deps) <= group_ids:
            raise BoundaryError('Invalid group-level dependencies')
        u['dependencies'] = list(dict.fromkeys(group_deps))
        refs = u.get('context', {})
        if not isinstance(refs, dict) or not set(refs) <= set(selected):
            raise BoundaryError('PE referenced a source outside V8 selection')
        used.update(refs)
        if refs:
            data = {key: selected[key] for key in refs}
            u['context'] = data
            u['source_material'] = data

    print("ASKLY_DEBUG_SELECTED:", list(selected), flush=True)
    print("ASKLY_DEBUG_USED:", list(used), flush=True)
    print("ASKLY_DEBUG_MISSING:", list(set(selected) - used), flush=True)
    print("ASKLY_DEBUG_PE_UNITS:", [
        {
            "unit_id": u.get("unit_id"),
            "prompt": u.get("prompt"),
            "output_types": u.get("output_types"),
            "context_refs": list(u.get("context", {}))
        }
        for u in units
    ], flush=True)

    if used != set(selected):
        raise BoundaryError('PE did not preserve all required selected sources; specify the source again')
    return result

def confirmed_output_packet(packet, selection, context_decision, original_prompt):
    """The confirmed response modality is distinct from the source modality."""
    allowed = {'text', 'code', 'image', 'chart', 'diagram'}
    confirmed = set(selection.get('selected_output_types', []))
    if not confirmed or not confirmed <= allowed:
        raise BoundaryError('Choose valid output types')
    units = packet['compression_units']
    media = {'.png', '.jpg', '.jpeg', '.webp', '.tif', '.tiff', '.bmp', '.gif'}
    image_source = any((Path(str(p.get('filename', ''))).suffix.lower() in media for p in context_decision.get('payload', [])))
    for unit in units:
        types = unit.get('output_types') or unit.get('output_type') or []
        if isinstance(types, str):
            types = [types]
        if not isinstance(types, list) or not all((isinstance(t, str) for t in types)):
            raise BoundaryError('Prompt Optimization returned invalid output types')
        types = list(dict.fromkeys((t.strip().lower() for t in types)))
        if confirmed == {'text'} and image_source and (len(units) == 1):
            if set(types) != {'text'}:
                unit['prompt'] = original_prompt.strip() + ('\nRespond in text using the supplied visual image. Do not generate a new image. Describe the supplied image accurately.\nRequested response styles: ' + ', '.join(selection.get('styles', [])))
                types = ['text']
        if not types or not set(types) <= confirmed:
            raise BoundaryError('Prompt Optimization proposed an unconfirmed output type. Start a new request and confirm the intended output')
        if 'image' in types and len(types) > 1:
            pass  # Mixed outputs handled by dependency-aware dispatch
        unit['output_types'] = types
        unit.pop('output_type', None)
    return packet
_original_confirmed_output_packet = confirmed_output_packet

def confirmed_output_packet(packet, selection, context_decision, original_prompt):
    result = _original_confirmed_output_packet(packet, selection, context_decision, original_prompt)
    source_types = context_decision.get('source_types', {})
    for unit in result.get('compression_units', []):
        sources = unit.get('source_material', {})
        unit['source_types'] = {key: source_types.get(key, 'unknown') for key in sources}
    return result

