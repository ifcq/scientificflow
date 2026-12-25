"""Development entry point: python -m scientificflow."""
import json

from scientificflow.demo import run_demo


def main() -> None:
    print(json.dumps(run_demo(), sort_keys=True))


if __name__ == "__main__":
    main()
