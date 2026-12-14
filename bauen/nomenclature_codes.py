import re


def code_for(text, rules):
    """Compara códigos inteiros; jamais transforma TM23 em TM2 ou TM3."""
    raw = re.sub(r'\s+', '', str(text or '')).upper()
    raw = raw.strip('.,;:()[]{}<>|')
    for rule in rules:
        if not rule.get('active', True):
            continue
        pattern = rule['pattern']
        mode = rule.get('port_mode', 'fixed')
        if pattern.endswith('#'):
            prefix = pattern[:-1]
            suffix = raw[len(prefix):] if raw.startswith(prefix) else ''
            # Número só de identificação (DF-012, AV12) tem até quatro algarismos.
            if not re.fullmatch(r'[1-9][0-9]?' if mode == 'suffix' else r'[0-9]{1,4}', suffix):
                continue
            number = int(suffix)
            # Um rótulo TM23 pode ser mistura de dois rótulos adjacentes.
            # Só 1..8 é admitido como quantidade; demais números exigem regra própria.
            if mode == 'suffix' and number > int(rule.get('maximum_suffix', 8)):
                continue
        elif raw == pattern:
            number = None
        else:
            continue
        return {'code': raw, 'rule_id': rule.get('id'), 'pattern': pattern,
                'family': rule['family'], 'category_id': rule['category_id'],
                'compatible_categories': rule.get('compatible_categories', []),
                'points_rj45': number if mode == 'suffix' else int(rule.get('port_value', 0))}
    return None


