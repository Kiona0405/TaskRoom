"""Serve the Mac's private kubectl exec stream on stdin/stdout."""
import json
import sys

import choices


def serve():
    previous = None
    for line in sys.stdin:
        request = json.loads(line)
        error = None
        if "answer" in request:
            try:
                choices.answer(request["id"], request["answer"])
            except ValueError as exc:
                error = str(exc)
        data = dict(agents=choices.agents(), questions=choices.pending(), error=error)
        if data == previous and not request:
            print('{"unchanged":true}', flush=True)
        else:
            print(json.dumps(data, ensure_ascii=False), flush=True)
            previous = data


if __name__ == "__main__":
    serve()
