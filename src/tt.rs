// Transposition table: caches search results by position key so that
// transpositions (the same position reached by different move orders)
// are not re-searched. Fixed size, depth-preferred replacement.
// The table lives for one `go` command (shared by all iterative
// deepening iterations); persisting it across commands is future work.

use crate::board::Move;
use crate::search::MATE_SCORE;

// Number of entries; the index is the key masked to this many bits.
// Entries are ~32 bytes, so this is a ~2MB table.
pub(crate) const TT_SIZE: usize = 1 << 16;

// How a stored score relates to the true score of the position.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub(crate) enum Flag {
    // The score is exact
    #[default]
    Exact,
    // The score is a lower bound (the search failed high)
    Lower,
    // The score is an upper bound (no move raised alpha)
    Upper,
}

#[derive(Clone, Copy, Default)]
pub(crate) struct Entry {
    pub(crate) key: u64,
    pub(crate) score: i32,
    pub(crate) depth: u8,
    pub(crate) flag: Flag,
    pub(crate) best: Option<Move>,
}

pub(crate) struct TranspositionTable {
    entries: Vec<Entry>,
}

impl TranspositionTable {
    pub(crate) fn new() -> Self {
        TranspositionTable {
            entries: vec![Entry::default(); TT_SIZE],
        }
    }

    // Empty the table (used on `ucinewgame`)
    pub(crate) fn clear(&mut self) {
        self.entries.fill(Entry::default());
    }

    // Look up a position. Returns None for empty slots: depth 0 is the
    // empty marker, and stores only happen at depth >= 1.
    pub(crate) fn probe(&self, key: u64) -> Option<Entry> {
        let entry = self.entries[(key as usize) & (TT_SIZE - 1)];
        if entry.depth > 0 && entry.key == key {
            Some(entry)
        } else {
            None
        }
    }

    // Store a result, normalizing mate scores to the storing node.
    // Depth-preferred replacement: a shallower store never evicts a
    // deeper entry, whether the key collides or matches.
    pub(crate) fn store(
        &mut self,
        key: u64,
        depth: u32,
        score: i32,
        flag: Flag,
        best: Option<Move>,
        ply: u32,
    ) {
        let index = (key as usize) & (TT_SIZE - 1);
        let existing = self.entries[index];
        if existing.depth > 0 && existing.depth as u32 > depth {
            return;
        }
        self.entries[index] = Entry {
            key,
            score: store_score(score, ply),
            // Depths never exceed the search cap (64), so u8 is safe
            depth: depth as u8,
            flag,
            best,
        };
    }
}

// Mate scores encode the distance from the root; normalize them to the
// storing node so an entry stays valid when probed at another ply.
pub(crate) fn store_score(score: i32, ply: u32) -> i32 {
    if score > MATE_SCORE / 2 {
        score + ply as i32
    } else if score < -MATE_SCORE / 2 {
        score - ply as i32
    } else {
        score
    }
}

// The inverse of store_score, applied on probe at the current ply.
pub(crate) fn probe_score(score: i32, ply: u32) -> i32 {
    if score > MATE_SCORE / 2 {
        score - ply as i32
    } else if score < -MATE_SCORE / 2 {
        score + ply as i32
    } else {
        score
    }
}
