"""Check the course limit of 14 physical lines per Python function."""

import ast
import sys
from pathlib import Path


def check_file(path):
    """Return functions exceeding the physical line limit."""
    tree = ast.parse(path.read_text(encoding='utf-8-sig'))
    return [
        (path, node.lineno, node.name)
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.end_lineno - node.lineno + 1 > 14
    ]


def main():
    """Report violations in application code and tests."""
    files = [
        path
        for app in ('accounts', 'videos', 'config', '.github/scripts')
        for path in Path(app).glob('*.py')
    ]
    files += [Path('manage.py'), Path('check_functions.py')]
    violations = [item for path in files for item in check_file(path)]
    for path, line, name in violations:
        print(f'{path}:{line}: {name} exceeds 14 lines')
    return bool(violations)


if __name__ == '__main__':
    sys.exit(main())
