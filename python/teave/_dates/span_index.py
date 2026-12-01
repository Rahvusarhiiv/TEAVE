"""Document-local interval lookups, preserving the caller's original ordering.

No source text or global cache is retained. Overlapping/nested/duplicate spans
are supported; optimising proximity queries must not change ambiguity handling.
"""
from bisect import bisect_left, bisect_right


class SpanIndex:
    def __init__(self, items, *, start=lambda item: item.start, end=lambda item: item.end):
        self.items = tuple(items)
        self._starts = tuple(start(item) for item in self.items)
        self._ends = tuple(end(item) for item in self.items)
        self._by_start = sorted(range(len(self.items)), key=self._starts.__getitem__)
        self._by_end = sorted(range(len(self.items)), key=self._ends.__getitem__)
        self._sorted_starts = [self._starts[i] for i in self._by_start]
        self._sorted_ends = [self._ends[i] for i in self._by_end]
        self._prefix_ends = []
        maximum = -1
        for i in self._by_start:
            maximum = max(maximum, self._ends[i])
            self._prefix_ends.append(maximum)

    def __iter__(self):
        return iter(self.items)

    def __len__(self):
        return len(self.items)

    def _ordered(self, indices):
        return [self.items[i] for i in sorted(indices)]

    def starting_between(self, lower, upper):
        """Items whose start lies in [lower, upper)."""
        left = bisect_left(self._sorted_starts, lower)
        right = bisect_left(self._sorted_starts, upper)
        return self._ordered(self._by_start[left:right])

    def ending_between(self, lower, upper):
        """Items whose end lies in [lower, upper], including both bounds."""
        left = bisect_left(self._sorted_ends, lower)
        right = bisect_right(self._sorted_ends, upper)
        return self._ordered(self._by_end[left:right])

    def contained(self, lower, upper):
        left = bisect_left(self._sorted_starts, lower)
        right = bisect_left(self._sorted_starts, upper)
        return self._ordered(i for i in self._by_start[left:right] if self._ends[i] <= upper)

    def overlaps(self, lower, upper):
        if upper <= lower:
            return []
        left = bisect_right(self._prefix_ends, lower)
        right = bisect_left(self._sorted_starts, upper)
        return self._ordered(i for i in self._by_start[left:right] if self._ends[i] > lower)

    def any_overlap(self, lower, upper):
        """Existence test without enumerating matching spans (including duplicates)."""
        right = bisect_left(self._sorted_starts, upper)
        return upper > lower and right > 0 and self._prefix_ends[right-1] > lower

    def nearest(self, lower, upper):
        """Nearest span by gap, then start, then original order; touching has gap 0."""
        left = bisect_right(self._prefix_ends, lower-1)
        right = bisect_left(self._sorted_starts, upper+1)
        touching = [i for i in self._by_start[left:right] if self._ends[i] >= lower]
        if touching:
            return self.items[min(touching, key=lambda i: (self._starts[i], i))]
        candidates = []
        before = bisect_right(self._sorted_ends, lower)
        if before:
            end = self._sorted_ends[before-1]
            candidates.extend(self._by_end[bisect_left(self._sorted_ends, end):before])
        after = bisect_left(self._sorted_starts, upper)
        if after < len(self.items):
            start = self._sorted_starts[after]
            candidates.extend(self._by_start[after:bisect_right(self._sorted_starts, start)])
        if not candidates:
            return None
        index = min(candidates, key=lambda i: (max(lower-self._ends[i], self._starts[i]-upper, 0),
                                               self._starts[i], i))
        return self.items[index]


class DisjointIntervals:
    """Incremental nonoverlapping integer intervals, preserving insertion priority."""
    def __init__(self):
        self._starts = []
        self._ends = []

    def claim(self, start, end):
        index = bisect_left(self._starts, start)
        if index and self._ends[index-1] > start:
            return False
        if index < len(self._starts) and self._starts[index] < end:
            return False
        self._starts.insert(index, start)
        self._ends.insert(index, end)
        return True
