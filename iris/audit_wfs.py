"""Read and validate the entire published dataset without writing rows."""
from collections import Counter

from .extract import ENDPOINT, LAYER, live


def main():
    page_size = 500
    print(f'endpoint={ENDPOINT} layer={LAYER} page_size={page_size}', flush=True)
    counts = Counter()
    for i, row in enumerate(live(page_size=page_size), start=1):
        counts[(row.source_crs, row.geometry['type'], row.reference_date.isoformat())] += 1
        if i % 2500 == 0:
            print(f'validated {i} records', flush=True)
    print(f'completed {sum(counts.values())} distinct records')
    for metadata, count in sorted(counts.items()):
        print(*metadata, count)


if __name__ == '__main__':
    main()
