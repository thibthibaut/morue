// Independent retrograde-analysis (tablebase) oracle for small endgames,
// written for E6-c verification (see E6-LOG.md). NOT part of the morue
// crate: compiled directly with rustc (std-only), lives in tools/.
//
// Solves exact win/draw/loss (side-to-move perspective) for these
// families, in dependency order:
//   F2a/F2b  KQK (queen either color)          ~0.5M states each
//   F3a/F3b  KRK (rook either color)           ~0.5M states each
//   F8a/F8b  KPK (pawn either color)           ~0.4M states each
//   F4a..F7a KQ vs KQ/KR/KB/KN (white queen)   ~30.5M states each
//   F4b..F7b mirror images (filled by mirror)  
//   F1a      KQKP, black pawn on its 7th       ~4.0M states
//   F1b      KQKP, white pawn on its 7th       ~4.0M states
//
// Modeled simplifications (documented, exact for every state reachable
// from the F1 families): no castling (a promoted rook never has
// rights, and KRK/KQKR values are only consumed via promotion
// transitions), no en passant (a pawn on its 7th rank never just
// double-pushed, and kings cannot capture en passant anyway).
// Constants: KK, KBK, KNK are draws.
//
// Usage:
//   retro_oracle solve   # solve everything, write target/oracle/*.bin
//   retro_oracle query   # read FEN lines on stdin, print W/D/L/X/? per line
//
// W/D/L is from the side-to-move perspective; X = illegal position,
// ? = family not modeled.

use std::collections::HashMap;
use std::fs;
use std::io::{self, BufRead, Write};
use std::time::Instant;

const UNKNOWN: u8 = 0;
const LOSS: u8 = 1;
const DRAW: u8 = 2;
const WIN: u8 = 3;
const INVALID: u8 = 255;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Color {
    W,
    B,
}

impl Color {
    fn opp(self) -> Color {
        match self {
            Color::W => Color::B,
            Color::B => Color::W,
        }
    }
    fn fwd(self) -> i32 {
        match self {
            Color::W => 8,
            Color::B => -8,
        }
    }
    fn start_rank(self) -> i32 {
        match self {
            Color::W => 1,
            Color::B => 6,
        }
    }
    fn last_rank(self) -> i32 {
        match self {
            Color::W => 7,
            Color::B => 0,
        }
    }
    fn ch(self) -> char {
        match self {
            Color::W => 'w',
            Color::B => 'b',
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, PartialOrd, Ord)]
enum Kind {
    P,
    N,
    B,
    R,
    Q,
    K,
}

impl Kind {
    fn ch(self) -> char {
        match self {
            Kind::P => 'p',
            Kind::N => 'n',
            Kind::B => 'b',
            Kind::R => 'r',
            Kind::Q => 'q',
            Kind::K => 'k',
        }
    }
    fn from_ch(c: char) -> Option<Kind> {
        match c {
            'p' => Some(Kind::P),
            'n' => Some(Kind::N),
            'b' => Some(Kind::B),
            'r' => Some(Kind::R),
            'q' => Some(Kind::Q),
            'k' => Some(Kind::K),
            _ => None,
        }
    }
}

type Role = (Color, Kind);

fn role_key(roles: &[Role]) -> String {
    let mut v: Vec<String> = roles
        .iter()
        .map(|(c, k)| format!("{}{}", c.ch(), k.ch()))
        .collect();
    v.sort();
    v.join(",")
}

const KNIGHT_DELTAS: [(i32, i32); 8] = [
    (1, 2),
    (2, 1),
    (2, -1),
    (1, -2),
    (-1, -2),
    (-2, -1),
    (-2, 1),
    (-1, 2),
];

struct Family {
    name: String,
    roles: Vec<Role>,
    // Per-role square predicate (e.g. pawn restricted to its 7th rank)
    constrain: Vec<Option<fn(i32) -> bool>>,
    size: usize,
    wdl: Vec<u8>,
    outdeg: Vec<u8>, // low 7 bits: undetermined successors; high bit: has draw successor
    solved: bool,
}

impl Family {
    fn new(name: &str, roles: Vec<Role>, constrain: Vec<Option<fn(i32) -> bool>>) -> Family {
        let n = roles.len();
        let mut size = 2usize;
        for _ in 0..n {
            size *= 64;
        }
        Family {
            name: name.to_string(),
            roles,
            constrain,
            size,
            wdl: vec![UNKNOWN; size],
            outdeg: vec![0; size],
            solved: false,
        }
    }

    fn n(&self) -> usize {
        self.roles.len()
    }

    // idx = (...(s0*64+s1)*64+...)*2 + stm
    fn index(&self, squares: &[i32], stm: Color) -> usize {
        let mut idx = 0usize;
        for &s in squares.iter().take(self.n()) {
            idx = idx * 64 + s as usize;
        }
        idx * 2 + (stm == Color::B) as usize
    }

    fn decode(&self, idx: usize) -> (Vec<i32>, Color) {
        let stm = if idx % 2 == 1 { Color::B } else { Color::W };
        let mut rest = idx / 2;
        let mut squares = vec![0i32; self.n()];
        for i in (0..self.n()).rev() {
            squares[i] = (rest % 64) as i32;
            rest /= 64;
        }
        (squares, stm)
    }
}

fn build_occ(n: usize, squares: &[i32]) -> [i8; 64] {
    let mut occ = [-1i8; 64];
    for i in 0..n {
        occ[squares[i] as usize] = i as i8;
    }
    occ
}

fn on_board(sq: i32) -> bool {
    (0..64).contains(&sq)
}

// Is `target` attacked by any piece of color `by`?
fn attacked(
    occ: &[i8; 64],
    roles: &[Role],
    squares: &[i32],
    target: i32,
    by: Color,
) -> bool {
    let n = roles.len();
    for i in 0..n {
        if roles[i].0 != by {
            continue;
        }
        let sq = squares[i];
        match roles[i].1 {
            Kind::P => {
                let fwd = by.fwd();
                for df in [-1, 1] {
                    let t = sq + fwd + df;
                    if t == target && on_board(t) && (t % 8 - sq % 8).abs() == 1 {
                        return true;
                    }
                }
            }
            Kind::N => {
                for (df, dr) in KNIGHT_DELTAS {
                    let f = sq % 8 + df;
                    let r = sq / 8 + dr;
                    if (0..8).contains(&f) && (0..8).contains(&r) && r * 8 + f == target {
                        return true;
                    }
                }
            }
            Kind::K => {
                let df = (sq % 8 - target % 8).abs();
                let dr = (sq / 8 - target / 8).abs();
                if df.max(dr) == 1 {
                    return true;
                }
            }
            Kind::B | Kind::R | Kind::Q => {
                let dr = (target / 8 - sq / 8).signum();
                let df = (target % 8 - sq % 8).signum();
                let diag = dr != 0 && dr.abs() == df.abs();
                let straight = (dr == 0) != (df == 0);
                let ok = match roles[i].1 {
                    Kind::B => diag,
                    Kind::R => straight,
                    _ => diag || straight,
                };
                if !ok || (dr == 0 && df == 0) {
                    continue;
                }
                // Walk from sq toward target; all intermediate empty
                let step = dr * 8 + df;
                let mut cur = sq + step;
                let mut clear = true;
                while cur != target {
                    if !on_board(cur) || occ[cur as usize] != -1 {
                        clear = false;
                        break;
                    }
                    cur += step;
                }
                if clear && on_board(cur) {
                    return true;
                }
            }
        }
    }
    false
}

fn king_square(roles: &[Role], squares: &[i32], color: Color) -> Option<i32> {
    for i in 0..roles.len() {
        if roles[i] == (color, Kind::K) {
            return Some(squares[i]);
        }
    }
    None
}

// A position is legal when squares are distinct, pawns are not on the
// first/last rank, kings are not adjacent, and the side NOT to move is
// not in check (it just moved and cannot have left its king attacked).
fn is_valid(fam: &Family, squares: &[i32], stm: Color) -> bool {
    let n = fam.n();
    let occ = build_occ(n, squares);
    for i in 0..n {
        let sq = squares[i];
        if !on_board(sq) {
            return false;
        }
        if let Some(pred) = fam.constrain[i] {
            if !pred(sq) {
                return false;
            }
        }
        if fam.roles[i].1 == Kind::P && (sq / 8 == 0 || sq / 8 == 7) {
            return false;
        }
        for j in (i + 1)..n {
            if squares[j] == sq {
                return false;
            }
        }
    }
    let wk = king_square(&fam.roles, squares, Color::W);
    let bk = king_square(&fam.roles, squares, Color::B);
    if let (Some(a), Some(b)) = (wk, bk) {
        let df = (a % 8 - b % 8).abs();
        let dr = (a / 8 - b / 8).abs();
        if df.max(dr) <= 1 {
            return false;
        }
    }
    // Side not to move must not be in check
    let not_stm = stm.opp();
    if let Some(k) = king_square(&fam.roles, squares, not_stm) {
        if attacked(&occ, &fam.roles, squares, k, stm) {
            return false;
        }
    }
    true
}

#[derive(Clone, Copy, Debug)]
struct MoveDesc {
    role: usize,
    to: i32,
    promo: Option<Kind>,
}

// Pseudo-legal moves for the side to move; moves capturing a king are
// never generated (such positions are illegal anyway).
fn gen_pseudo(fam: &Family, squares: &[i32], stm: Color) -> Vec<MoveDesc> {
    let n = fam.n();
    let occ = build_occ(n, squares);
    let mut moves = Vec::new();
    for i in 0..n {
        if fam.roles[i].0 != stm {
            continue;
        }
        let sq = squares[i];
        let kind = fam.roles[i].1;
        let mut push = |to: i32, promo: Option<Kind>, moves: &mut Vec<MoveDesc>| {
            if !on_board(to) {
                return;
            }
            match occ[to as usize] {
                -1 => moves.push(MoveDesc { role: i, to, promo }),
                j => {
                    // Captures: enemy piece only, never a king
                    if fam.roles[j as usize].0 != stm && fam.roles[j as usize].1 != Kind::K {
                        moves.push(MoveDesc { role: i, to, promo });
                    }
                }
            }
        };
        match kind {
            Kind::K => {
                for dr in -1..=1 {
                    for df in -1..=1 {
                        if dr == 0 && df == 0 {
                            continue;
                        }
                        let f = sq % 8 + df;
                        let r = sq / 8 + dr;
                        if (0..8).contains(&f) && (0..8).contains(&r) {
                            push(r * 8 + f, None, &mut moves);
                        }
                    }
                }
            }
            Kind::N => {
                for (df, dr) in KNIGHT_DELTAS {
                    let f = sq % 8 + df;
                    let r = sq / 8 + dr;
                    if (0..8).contains(&f) && (0..8).contains(&r) {
                        push(r * 8 + f, None, &mut moves);
                    }
                }
            }
            Kind::B | Kind::R | Kind::Q => {
                let mut dirs: Vec<(i32, i32)> = Vec::new();
                if kind != Kind::B {
                    dirs.extend([(0, 1), (0, -1), (1, 0), (-1, 0)]);
                }
                if kind != Kind::R {
                    dirs.extend([(1, 1), (1, -1), (-1, 1), (-1, -1)]);
                }
                for (df, dr) in dirs {
                    let mut f = sq % 8 + df;
                    let mut r = sq / 8 + dr;
                    while (0..8).contains(&f) && (0..8).contains(&r) {
                        let to = r * 8 + f;
                        match occ[to as usize] {
                            -1 => moves.push(MoveDesc { role: i, to, promo: None }),
                            j => {
                                if fam.roles[j as usize].0 != stm
                                    && fam.roles[j as usize].1 != Kind::K
                                {
                                    moves.push(MoveDesc { role: i, to, promo: None });
                                }
                                break;
                            }
                        }
                        f += df;
                        r += dr;
                    }
                }
            }
            Kind::P => {
                let fwd = stm.fwd();
                let one = sq + fwd;
                if on_board(one) && occ[one as usize] == -1 {
                    if one / 8 == stm.last_rank() {
                        for p in [Kind::Q, Kind::R, Kind::B, Kind::N] {
                            moves.push(MoveDesc { role: i, to: one, promo: Some(p) });
                        }
                    } else {
                        moves.push(MoveDesc { role: i, to: one, promo: None });
                        let two = sq + 2 * fwd;
                        if sq / 8 == stm.start_rank()
                            && on_board(two)
                            && occ[two as usize] == -1
                        {
                            moves.push(MoveDesc { role: i, to: two, promo: None });
                        }
                    }
                }
                for df in [-1, 1] {
                    let to = sq + fwd + df;
                    if !on_board(to) || (to % 8 - sq % 8).abs() != 1 {
                        continue;
                    }
                    if let j @ 0.. = occ[to as usize] {
                        if fam.roles[j as usize].0 != stm && fam.roles[j as usize].1 != Kind::K {
                            if to / 8 == stm.last_rank() {
                                for p in [Kind::Q, Kind::R, Kind::B, Kind::N] {
                                    moves.push(MoveDesc { role: i, to, promo: Some(p) });
                                }
                            } else {
                                moves.push(MoveDesc { role: i, to, promo: None });
                            }
                        }
                    }
                }
            }
        }
    }
    moves
}

// Legal moves: pseudo-legal moves that leave the mover's king safe.
// A captured piece is parked off-board (sentinel 512) before the
// safety check: leaving it on its square would let it keep "attacking"
// from there and wrongly filter captures of checking pieces (bug found
// 2027-01-01 via F4a_KQKQ differential check against python-chess:
// Qa1xf1+ in 8/8/8/8/5K2/8/6k1/Q4q2 w was missing).
fn gen_legal(fam: &Family, squares: &[i32], stm: Color) -> Vec<MoveDesc> {
    let pseudo = gen_pseudo(fam, squares, stm);
    let n = fam.n();
    let occ0 = build_occ(n, squares);
    let mut legal = Vec::new();
    for m in pseudo {
        let mut ns = squares.to_vec();
        ns[m.role] = m.to;
        let captured = occ0[m.to as usize];
        if captured >= 0 && captured as usize != m.role {
            ns[captured as usize] = 512; // off-board sentinel: removed
        }
        let mut occ = [-1i8; 64];
        for i in 0..n {
            let sq = ns[i];
            if sq >= 64 {
                continue;
            }
            occ[sq as usize] = i as i8;
        }
        let king = king_square(&fam.roles, &ns, stm);
        let safe = match king {
            Some(k) => !attacked(&occ, &fam.roles, &ns, k, stm.opp()),
            None => false,
        };
        if safe {
            legal.push(m);
        }
    }
    legal
}

enum Succ {
    Const(u8),
    State(usize, usize), // family index, state index
}

struct Oracle {
    fams: Vec<Family>,
    by_key: HashMap<String, usize>,
}

impl Oracle {
    fn new() -> Oracle {
        let mut o = Oracle {
            fams: Vec::new(),
            by_key: HashMap::new(),
        };
        // Small families, both orientations solved explicitly
        o.add("F2a_KQK_wq", vec![(Color::W, Kind::K), (Color::W, Kind::Q), (Color::B, Kind::K)], vec![None, None, None]);
        o.add("F2b_KQK_bq", vec![(Color::B, Kind::K), (Color::B, Kind::Q), (Color::W, Kind::K)], vec![None, None, None]);
        o.add("F3a_KRK_wr", vec![(Color::W, Kind::K), (Color::W, Kind::R), (Color::B, Kind::K)], vec![None, None, None]);
        o.add("F3b_KRK_br", vec![(Color::B, Kind::K), (Color::B, Kind::R), (Color::W, Kind::K)], vec![None, None, None]);
        o.add("F8a_KPK_bp", vec![(Color::W, Kind::K), (Color::B, Kind::K), (Color::B, Kind::P)], vec![None, None, None]);
        o.add("F8b_KPK_wp", vec![(Color::B, Kind::K), (Color::W, Kind::K), (Color::W, Kind::P)], vec![None, None, None]);
        // Promotion target families (white queen side), solved explicitly.
        // KQKQ is color-symmetric as a multiset, so F4a alone covers
        // both orientations (no separate mirror family needed).
        o.add("F4a_KQKQ", vec![(Color::W, Kind::K), (Color::W, Kind::Q), (Color::B, Kind::K), (Color::B, Kind::Q)], vec![None; 4]);
        o.add("F5a_KQKR", vec![(Color::W, Kind::K), (Color::W, Kind::Q), (Color::B, Kind::K), (Color::B, Kind::R)], vec![None; 4]);
        o.add("F6a_KQKB", vec![(Color::W, Kind::K), (Color::W, Kind::Q), (Color::B, Kind::K), (Color::B, Kind::B)], vec![None; 4]);
        o.add("F7a_KQKN", vec![(Color::W, Kind::K), (Color::W, Kind::Q), (Color::B, Kind::K), (Color::B, Kind::N)], vec![None; 4]);
        // Mirror images (black queen vs white piece), filled from the
        // explicit solves. Roles are the color-mirror of the "a"
        // family in the same order.
        o.add("F5b_KQKR", vec![(Color::B, Kind::K), (Color::B, Kind::Q), (Color::W, Kind::K), (Color::W, Kind::R)], vec![None; 4]);
        o.add("F6b_KQKB", vec![(Color::B, Kind::K), (Color::B, Kind::Q), (Color::W, Kind::K), (Color::W, Kind::B)], vec![None; 4]);
        o.add("F7b_KQKN", vec![(Color::B, Kind::K), (Color::B, Kind::Q), (Color::W, Kind::K), (Color::W, Kind::N)], vec![None; 4]);
        // KQKP with the defender's pawn on its 7th rank
        fn rank1(sq: i32) -> bool {
            sq / 8 == 1
        }
        fn rank6(sq: i32) -> bool {
            sq / 8 == 6
        }
        o.add("F1a_KQKP7_bp", vec![(Color::W, Kind::K), (Color::W, Kind::Q), (Color::B, Kind::K), (Color::B, Kind::P)], vec![None, None, None, Some(rank1 as fn(i32) -> bool)]);
        o.add("F1b_KQKP7_wp", vec![(Color::B, Kind::K), (Color::B, Kind::Q), (Color::W, Kind::K), (Color::W, Kind::P)], vec![None, None, None, Some(rank6 as fn(i32) -> bool)]);
        o
    }

    fn add(&mut self, name: &str, roles: Vec<Role>, constrain: Vec<Option<fn(i32) -> bool>>) {
        let key = role_key(&roles);
        let idx = self.fams.len();
        self.fams.push(Family::new(name, roles, constrain));
        self.by_key.insert(key, idx);
    }

    fn fam(&self, name: &str) -> usize {
        self.fams
            .iter()
            .position(|f| f.name == name)
            .unwrap_or_else(|| panic!("family {name} not found"))
    }

    // Map a successor (after applying `m` to `squares` with `stm`) to a
    // value source. Panics on unmodeled multisets (oracle bug).
    fn map_successor(&self, fi: usize, squares: &[i32], stm: Color, m: &MoveDesc) -> Succ {
        let fam = &self.fams[fi];
        let n = fam.n();
        let occ = build_occ(n, squares);
        let captured = occ[m.to as usize];
        let mut roles: Vec<Role> = fam.roles.clone();
        if let Some(p) = m.promo {
            roles[m.role] = (roles[m.role].0, p);
        }
        if captured >= 0 {
            roles.remove(captured as usize);
        }
        let key = role_key(&roles);
        // Constants: bare kings, and king + single minor vs king, are draws
        let kings = roles.iter().filter(|r| r.1 == Kind::K).count();
        let minors = roles
            .iter()
            .filter(|r| r.1 == Kind::N || r.1 == Kind::B)
            .count();
        let others = roles.len() - kings - minors;
        if others == 0 && ((kings == 2 && minors == 0) || (kings == 2 && minors == 1 && roles.len() == 3)) {
            return Succ::Const(DRAW);
        }
        let Some(&tfi) = self.by_key.get(&key) else {
            panic!("unmodeled successor multiset {key} from {}", fam.name);
        };
        let tfam = &self.fams[tfi];
        // Build the successor squares in the target family's role order
        let mut new_squares: Vec<i32> = squares.to_vec();
        new_squares[m.role] = m.to;
        if captured >= 0 {
            new_squares.remove(captured as usize);
        }
        if let Some(p) = m.promo {
            // role kind changed; roles vector already updated above
            let _ = p;
        }
        let mut t_squares = vec![0i32; tfam.n()];
        for (j, trole) in tfam.roles.iter().enumerate() {
            let mut found = None;
            for (i, srole) in roles.iter().enumerate() {
                if srole == trole {
                    found = Some(new_squares[i]);
                    break;
                }
            }
            t_squares[j] = found.unwrap_or_else(|| panic!("role {:?} missing in successor of {}", trole, fam.name));
        }
        let stm_t = stm.opp();
        Succ::State(tfi, tfam.index(&t_squares, stm_t))
    }

    // Solve one family; all families it transitions into must be solved.
    fn solve_family(&mut self, fi: usize) {
        let t0 = Instant::now();
        let (size, n) = {
            let f = &self.fams[fi];
            (f.size, f.n())
        };
        let mut queue: Vec<u32> = Vec::new();
        // Init pass
        for idx in 0..size {
            let (squares, stm) = self.fams[fi].decode(idx);
            if !is_valid(&self.fams[fi], &squares, stm) {
                self.fams[fi].wdl[idx] = INVALID;
                continue;
            }
            let moves = gen_legal(&self.fams[fi], &squares, stm);
            if moves.is_empty() {
                let occ = build_occ(n, &squares);
                let king = king_square(&self.fams[fi].roles, &squares, stm);
                let in_check = match king {
                    Some(k) => attacked(&occ, &self.fams[fi].roles, &squares, k, stm.opp()),
                    None => false,
                };
                self.fams[fi].wdl[idx] = if in_check { LOSS } else { DRAW };
                queue.push(idx as u32);
                continue;
            }
            let mut outdeg = moves.len() as u8;
            let mut has_draw = false;
            let mut immediate_win = false;
            for m in &moves {
                match self.map_successor(fi, &squares, stm, m) {
                    Succ::Const(v) => {
                        if v == LOSS {
                            immediate_win = true;
                        } else {
                            outdeg -= 1;
                            if v == DRAW {
                                has_draw = true;
                            }
                        }
                    }
                    Succ::State(tfi, tidx) => {
                        if tfi == fi {
                            // in-family: counted, processed during propagation
                        } else {
                            let v = self.fams[tfi].wdl[tidx];
                            assert!(self.fams[tfi].solved, "target family {} not solved before {}", self.fams[tfi].name, self.fams[fi].name);
                            if v == LOSS {
                                immediate_win = true;
                            } else if v == UNKNOWN || v == INVALID {
                                panic!("bad target value in {} -> {}", self.fams[fi].name, self.fams[tfi].name);
                            } else {
                                outdeg -= 1;
                                if v == DRAW {
                                    has_draw = true;
                                }
                            }
                        }
                    }
                }
            }
            if immediate_win {
                self.fams[fi].wdl[idx] = WIN;
                queue.push(idx as u32);
            } else {
                self.fams[fi].outdeg[idx] = outdeg | ((has_draw as u8) << 7);
                if outdeg == 0 {
                    self.fams[fi].wdl[idx] = if has_draw { DRAW } else { LOSS };
                    queue.push(idx as u32);
                }
            }
        }
        // Propagation with on-the-fly in-family predecessor generation
        while let Some(tidx) = queue.pop() {
            let tidx = tidx as usize;
            let v_t = self.fams[fi].wdl[tidx];
            let (t_squares, t_stm) = self.fams[fi].decode(tidx);
            let mover = t_stm.opp();
            let t_occ = build_occ(n, &t_squares);
            for i in 0..n {
                if self.fams[fi].roles[i].0 != mover {
                    continue;
                }
                let d = t_squares[i];
                let kind = self.fams[fi].roles[i].1;
                // Candidate origins o from which piece i could have moved to d
                let mut origins: Vec<i32> = Vec::new();
                match kind {
                    Kind::K => {
                        for dr in -1..=1 {
                            for df in -1..=1 {
                                if dr == 0 && df == 0 {
                                    continue;
                                }
                                let f = d % 8 + df;
                                let r = d / 8 + dr;
                                if (0..8).contains(&f) && (0..8).contains(&r) {
                                    origins.push(r * 8 + f);
                                }
                            }
                        }
                    }
                    Kind::N => {
                        for (df, dr) in KNIGHT_DELTAS {
                            let f = d % 8 + df;
                            let r = d / 8 + dr;
                            if (0..8).contains(&f) && (0..8).contains(&r) {
                                origins.push(r * 8 + f);
                            }
                        }
                    }
                    Kind::B | Kind::R | Kind::Q => {
                        let mut dirs: Vec<(i32, i32)> = Vec::new();
                        if kind != Kind::B {
                            dirs.extend([(0, 1), (0, -1), (1, 0), (-1, 0)]);
                        }
                        if kind != Kind::R {
                            dirs.extend([(1, 1), (1, -1), (-1, 1), (-1, -1)]);
                        }
                        for (df, dr) in dirs {
                            let mut f = d % 8 + df;
                            let mut r = d / 8 + dr;
                            while (0..8).contains(&f) && (0..8).contains(&r) {
                                let o = r * 8 + f;
                                if t_occ[o as usize] != -1 {
                                    break; // blocked in t; in s the path must be clear too
                                }
                                origins.push(o);
                                f += df;
                                r += dr;
                            }
                        }
                    }
                    Kind::P => {
                        let fwd = mover.fwd();
                        let o1 = d - fwd;
                        if on_board(o1) {
                            origins.push(o1);
                            let o2 = d - 2 * fwd;
                            if on_board(o2) && o2 / 8 == mover.start_rank() && t_occ[(d - fwd) as usize] == -1
                            {
                                origins.push(o2);
                            }
                        }
                    }
                }
                for o in origins {
                    if o == d || t_occ[o as usize] != -1 {
                        continue;
                    }
                    // Build candidate predecessor s
                    let mut s_squares = t_squares.clone();
                    s_squares[i] = o;
                    let s_stm = mover;
                    if !is_valid(&self.fams[fi], &s_squares, s_stm) {
                        continue;
                    }
                    // The move i: o -> d must be pseudo-legal in s (path clear)
                    if !reverse_path_clear(&self.fams[fi], &s_squares, i, o, d) {
                        continue;
                    }
                    let sidx = self.fams[fi].index(&s_squares, s_stm);
                    if self.fams[fi].wdl[sidx] != UNKNOWN {
                        continue;
                    }
                    if v_t == LOSS {
                        self.fams[fi].wdl[sidx] = WIN;
                        queue.push(sidx as u32);
                    } else {
                        let od = self.fams[fi].outdeg[sidx];
                        let cnt = od & 0x7f;
                        let mut hd = od >> 7;
                        let cnt = cnt - 1;
                        if v_t == DRAW {
                            hd = 1;
                        }
                        self.fams[fi].outdeg[sidx] = cnt | (hd << 7);
                        if cnt == 0 {
                            self.fams[fi].wdl[sidx] = if hd == 1 { DRAW } else { LOSS };
                            queue.push(sidx as u32);
                        }
                    }
                }
            }
        }
        // Remaining unknown valid states are draws
        let mut counts = [0u64; 4];
        for idx in 0..size {
            let v = self.fams[fi].wdl[idx];
            match v {
                UNKNOWN => {
                    self.fams[fi].wdl[idx] = DRAW;
                    counts[DRAW as usize] += 1;
                }
                INVALID => {}
                _ => counts[v as usize] += 1,
            }
        }
        self.fams[fi].solved = true;
        eprintln!(
            "solved {} in {:.1}s: win {} draw {} loss {} (invalid {})",
            self.fams[fi].name,
            t0.elapsed().as_secs_f64(),
            counts[WIN as usize],
            counts[DRAW as usize],
            counts[LOSS as usize],
            size as u64 - counts[WIN as usize] - counts[DRAW as usize] - counts[LOSS as usize]
        );
    }

    // Fill family `dst` as the mirror image of solved family `src`.
    // dst's roles must be the color-mirror of src's roles in the same
    // order; WDL (side-to-move perspective) is mirror-invariant.
    fn mirror_fill(&mut self, src_name: &str, dst_name: &str) {
        let si = self.fam(src_name);
        let di = self.fam(dst_name);
        assert_eq!(self.fams[si].n(), self.fams[di].n());
        for i in 0..self.fams[si].n() {
            assert_eq!(
                self.fams[si].roles[i].1, self.fams[di].roles[i].1,
                "mirror role kind mismatch"
            );
            assert_eq!(
                self.fams[si].roles[i].0.opp(),
                self.fams[di].roles[i].0,
                "mirror role color mismatch"
            );
        }
        let size = self.fams[si].size;
        for v in self.fams[di].wdl.iter_mut() {
            *v = INVALID;
        }
        for idx in 0..size {
            let v = self.fams[si].wdl[idx];
            if v == INVALID {
                continue;
            }
            let (squares, stm) = self.fams[si].decode(idx);
            let ms: Vec<i32> = squares.iter().map(|s| s ^ 56).collect();
            let mstm = stm.opp();
            let didx = self.fams[di].index(&ms, mstm);
            self.fams[di].wdl[didx] = v;
        }
        self.fams[di].solved = true;
        eprintln!("mirror-filled {} from {}", self.fams[di].name, self.fams[si].name);
    }

    fn write_files(&self, dir: &str) {
        fs::create_dir_all(dir).unwrap();
        let mut meta = String::new();
        for f in &self.fams {
            let path = format!("{}/{}.bin", dir, f.name);
            fs::write(&path, &f.wdl).unwrap();
            let roles: Vec<String> = f
                .roles
                .iter()
                .map(|(c, k)| format!("{}{}", c.ch(), k.ch()))
                .collect();
            meta.push_str(&format!("{}\t{}\t{}\n", f.name, f.size, roles.join(",")));
        }
        fs::write(format!("{}/meta.tsv", dir), meta).unwrap();
        eprintln!("wrote oracle files to {dir}");
    }
}

// Is the reverse move i: o -> d pseudo-legal in the candidate
// predecessor s (path clear, pawn push rules)? Captures and promotions
// are cross-family and never reach this check.
fn reverse_path_clear(fam: &Family, s_squares: &[i32], i: usize, o: i32, d: i32) -> bool {
    let n = fam.n();
    let occ = build_occ(n, s_squares);
    let kind = fam.roles[i].1;
    let color = fam.roles[i].0;
    match kind {
        Kind::K | Kind::N => true, // geometry already verified by candidate gen
        Kind::B | Kind::R | Kind::Q => {
            let dr = (d / 8 - o / 8).signum();
            let df = (d % 8 - o % 8).signum();
            let step = dr * 8 + df;
            let mut cur = o + step;
            while cur != d {
                if !on_board(cur) || occ[cur as usize] != -1 {
                    return false;
                }
                cur += step;
            }
            true
        }
        Kind::P => {
            let fwd = color.fwd();
            if d == o + fwd {
                // single push: d must be empty in s (it is: the piece moved o->d)
                occ[d as usize] == -1
            } else if d == o + 2 * fwd {
                o / 8 == color.start_rank() && occ[o as usize + fwd as usize] == -1 && occ[d as usize] == -1
            } else {
                false
            }
        }
    }
}

fn solve_all() {
    solve_impl(true);
}

fn solve_small() {
    solve_impl(false);
}

fn solve_impl(full: bool) {
    let mut o = Oracle::new();
    let order = [
        "F2a_KQK_wq",
        "F2b_KQK_bq",
        "F3a_KRK_wr",
        "F3b_KRK_br",
        "F8a_KPK_bp",
        "F8b_KPK_wp",
        "F4a_KQKQ",
        "F5a_KQKR",
        "F6a_KQKB",
        "F7a_KQKN",
    ];
    let n_small = 6;
    for (i, name) in order.iter().enumerate() {
        if !full && i >= n_small {
            break;
        }
        let fi = o.fam(name);
        o.solve_family(fi);
    }
    if !full {
        o.write_files("target/oracle_small");
        return;
    }
    for (src, dst) in [
        ("F5a_KQKR", "F5b_KQKR"),
        ("F6a_KQKB", "F6b_KQKB"),
        ("F7a_KQKN", "F7b_KQKN"),
    ] {
        o.mirror_fill(src, dst);
    }
    for name in ["F1a_KQKP7_bp", "F1b_KQKP7_wp"] {
        let fi = o.fam(name);
        o.solve_family(fi);
    }
    // Mirror consistency check between the two explicit KQKP7 solves
    let ai = o.fam("F1a_KQKP7_bp");
    let bi = o.fam("F1b_KQKP7_wp");
    let mut mismatches = 0u64;
    let mut checked = 0u64;
    for idx in 0..o.fams[ai].size {
        let v = o.fams[ai].wdl[idx];
        if v == INVALID {
            continue;
        }
        let (squares, stm) = o.fams[ai].decode(idx);
        // F1a roles: WK,WQ,BK,BP ; mirror -> BK,BQ,WK,WP = F1b roles order
        let ms: Vec<i32> = squares.iter().map(|s| s ^ 56).collect();
        let didx = o.fams[bi].index(&ms, stm.opp());
        checked += 1;
        if o.fams[bi].wdl[didx] != v {
            mismatches += 1;
        }
    }
    eprintln!(
        "mirror consistency F1a vs F1b: {} checked, {} mismatches",
        checked, mismatches
    );
    assert_eq!(mismatches, 0, "mirror consistency failed");
    o.write_files("target/oracle");
}

// Query mode: load solved families, answer FEN lines on stdin.
// Usage: retro_oracle query [dir]   (default dir: target/oracle)
fn query() {
    let dir = std::env::args()
        .nth(2)
        .unwrap_or_else(|| "target/oracle".to_string());
    let meta = fs::read_to_string(format!("{dir}/meta.tsv")).unwrap();
    let mut fams: Vec<(String, usize, Vec<Role>, Vec<u8>)> = Vec::new();
    let mut by_key: HashMap<String, usize> = HashMap::new();
    for line in meta.lines() {
        let parts: Vec<&str> = line.split('\t').collect();
        let name = parts[0].to_string();
        let size: usize = parts[1].parse().unwrap();
        let roles: Vec<Role> = parts[2]
            .split(',')
            .map(|r| {
                let mut ch = r.chars();
                let c = match ch.next().unwrap() {
                    'w' => Color::W,
                    'b' => Color::B,
                    _ => panic!("bad role"),
                };
                let k = Kind::from_ch(ch.next().unwrap()).unwrap();
                (c, k)
            })
            .collect();
        let wdl = fs::read(format!("{dir}/{name}.bin")).unwrap();
        assert_eq!(wdl.len(), size);
        by_key.insert(role_key(&roles), fams.len());
        fams.push((name, size, roles, wdl));
    }
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        let fen = line.trim();
        if fen.is_empty() {
            continue;
        }
        let answer = answer_fen(&fams, &by_key, fen);
        writeln!(out, "{answer}").unwrap();
    }
}

// Debug mode: for each FEN line on stdin, print the legal moves and
// the value each successor maps to, through the same code paths as the
// solver. Usage: retro_oracle debug [dir]
fn debug() {
    let dir = std::env::args()
        .nth(2)
        .unwrap_or_else(|| "target/oracle".to_string());
    let meta = fs::read_to_string(format!("{dir}/meta.tsv")).unwrap();
    let mut fams: Vec<Family> = Vec::new();
    let mut by_key: HashMap<String, usize> = HashMap::new();
    for line in meta.lines() {
        let parts: Vec<&str> = line.split('\t').collect();
        let name = parts[0].to_string();
        let size: usize = parts[1].parse().unwrap();
        let roles: Vec<Role> = parts[2]
            .split(',')
            .map(|r| {
                let mut ch = r.chars();
                let c = match ch.next().unwrap() {
                    'w' => Color::W,
                    'b' => Color::B,
                    _ => panic!("bad role"),
                };
                let k = Kind::from_ch(ch.next().unwrap()).unwrap();
                (c, k)
            })
            .collect();
        let wdl = fs::read(format!("{dir}/{name}.bin")).unwrap();
        assert_eq!(wdl.len(), size);
        let n = roles.len();
        by_key.insert(role_key(&roles), fams.len());
        fams.push(Family {
            name,
            roles,
            constrain: vec![None; n],
            size,
            wdl,
            outdeg: Vec::new(),
            solved: true,
        });
    }
    let oracle = Oracle { fams, by_key };
    let stdin = io::stdin();
    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());
    for line in stdin.lock().lines() {
        let Ok(line) = line else { break };
        let fen = line.trim();
        if fen.is_empty() {
            continue;
        }
        // Parse like answer_fen
        let mut parts = fen.split_whitespace();
        let Some(placement) = parts.next() else { continue };
        let stm = match parts.next() {
            Some("w") => Color::W,
            Some("b") => Color::B,
            _ => continue,
        };
        let mut pieces: Vec<(Role, i32)> = Vec::new();
        let ranks: Vec<&str> = placement.split('/').collect();
        if ranks.len() != 8 {
            continue;
        }
        for (ri, rank) in ranks.iter().enumerate() {
            let rank_idx = 7 - ri as i32;
            let mut file = 0i32;
            for c in rank.chars() {
                if c.is_ascii_digit() {
                    file += c.to_digit(10).unwrap() as i32;
                    continue;
                }
                let color = if c.is_ascii_uppercase() { Color::W } else { Color::B };
                let Some(kind) = Kind::from_ch(c.to_ascii_lowercase()) else { break };
                pieces.push(((color, kind), rank_idx * 8 + file));
                file += 1;
            }
        }
        let roles: Vec<Role> = pieces.iter().map(|(r, _)| *r).collect();
        let key = role_key(&roles);
        let Some(&fi) = oracle.by_key.get(&key) else {
            writeln!(out, "{fen} -> family not modeled").unwrap();
            continue;
        };
        let froles = oracle.fams[fi].roles.clone();
        let mut squares = vec![0i32; froles.len()];
        let mut ok = true;
        for (j, trole) in froles.iter().enumerate() {
            let mut found = None;
            for (r, sq) in &pieces {
                if r == trole {
                    found = Some(*sq);
                    break;
                }
            }
            match found {
                Some(sq) => squares[j] = sq,
                None => {
                    ok = false;
                    break;
                }
            }
        }
        if !ok {
            continue;
        }
        writeln!(out, "{fen} -> family {}", oracle.fams[fi].name).unwrap();
        if !is_valid(&oracle.fams[fi], &squares, stm) {
            writeln!(out, "  INVALID position").unwrap();
            continue;
        }
        let idx = oracle.fams[fi].index(&squares, stm);
        writeln!(out, "  state value = {}", oracle.fams[fi].wdl[idx]).unwrap();
        let moves = gen_legal(&oracle.fams[fi], &squares, stm);
        for m in &moves {
            let from = squares[m.role];
            match oracle.map_successor(fi, &squares, stm, m) {
                Succ::Const(v) => {
                    writeln!(out, "  {:?} {}->{} promo{:?}: Const({})", m.role, from, m.to, m.promo, v)
                        .unwrap()
                }
                Succ::State(tfi, tidx) => {
                    writeln!(
                        out,
                        "  {:?} {}->{} promo{:?}: {} idx{} = {}",
                        m.role, from, m.to, m.promo, oracle.fams[tfi].name, tidx,
                        oracle.fams[tfi].wdl[tidx]
                    )
                    .unwrap()
                }
            }
        }
    }
}

fn answer_fen(
    fams: &[(String, usize, Vec<Role>, Vec<u8>)],
    by_key: &HashMap<String, usize>,
    fen: &str,
) -> String {
    let mut parts = fen.split_whitespace();
    let Some(placement) = parts.next() else { return "?".into() };
    let stm = match parts.next() {
        Some("w") => Color::W,
        Some("b") => Color::B,
        _ => return "?".into(),
    };
    // Parse pieces
    let mut pieces: Vec<(Role, i32)> = Vec::new();
    let ranks: Vec<&str> = placement.split('/').collect();
    if ranks.len() != 8 {
        return "?".into();
    }
    for (ri, rank) in ranks.iter().enumerate() {
        let rank_idx = 7 - ri as i32;
        let mut file = 0i32;
        for c in rank.chars() {
            if c.is_ascii_digit() {
                file += c.to_digit(10).unwrap() as i32;
                continue;
            }
            let color = if c.is_ascii_uppercase() { Color::W } else { Color::B };
            let Some(kind) = Kind::from_ch(c.to_ascii_lowercase()) else {
                return "?".into();
            };
            pieces.push(((color, kind), rank_idx * 8 + file));
            file += 1;
        }
    }
    let roles: Vec<Role> = pieces.iter().map(|(r, _)| *r).collect();
    let key = role_key(&roles);
    let Some(&fi) = by_key.get(&key) else {
        return "?".into();
    };
    let (name, _size, froles, wdl) = &fams[fi];
    // Build squares in family role order
    let mut squares = vec![0i32; froles.len()];
    for (j, trole) in froles.iter().enumerate() {
        let mut found = None;
        for (r, sq) in &pieces {
            if r == trole {
                found = Some(*sq);
                break;
            }
        }
        let Some(sq) = found else { return "?".into() };
        squares[j] = sq;
    }
    // Rebuild a temporary Family for decode/index/validity
    let fam = Family {
        name: name.clone(),
        roles: froles.clone(),
        constrain: vec![None; froles.len()],
        size: wdl.len(),
        wdl: Vec::new(),
        outdeg: Vec::new(),
        solved: true,
    };
    // Pawn rank constraints are re-checked here for the KQKP7 families
    if name.starts_with("F1a") && squares[3] / 8 != 1 {
        return "?".into();
    }
    if name.starts_with("F1b") && squares[3] / 8 != 6 {
        return "?".into();
    }
    if !is_valid(&fam, &squares, stm) {
        return "X".into();
    }
    let idx = fam.index(&squares, stm);
    match wdl[idx] {
        WIN => "W".into(),
        DRAW => "D".into(),
        LOSS => "L".into(),
        INVALID => "X".into(),
        _ => "?".into(),
    }
}

// Exhaustive structural validation of the small families against
// independent theory:
// - KQK: queen side to move is always a win; lone king to move draws
//   iff it is stalemated now or can capture the queen immediately
//   (queen adjacent and undefended by the queen-side king), else loses.
// - KRK: same shape with the rook.
// Reports every violation; exits non-zero if any.
fn validate() {
    let dir = std::env::args()
        .nth(2)
        .unwrap_or_else(|| "target/oracle_small".to_string());
    let meta = fs::read_to_string(format!("{dir}/meta.tsv")).unwrap();
    let mut fams: Vec<(String, Vec<Role>, Vec<u8>)> = Vec::new();
    for line in meta.lines() {
        let parts: Vec<&str> = line.split('\t').collect();
        let roles: Vec<Role> = parts[2]
            .split(',')
            .map(|r| {
                let mut ch = r.chars();
                let c = match ch.next().unwrap() {
                    'w' => Color::W,
                    'b' => Color::B,
                    _ => panic!("bad role"),
                };
                (c, Kind::from_ch(ch.next().unwrap()).unwrap())
            })
            .collect();
        let wdl = fs::read(format!("{dir}/{}.bin", parts[0])).unwrap();
        fams.push((parts[0].to_string(), roles, wdl));
    }
    let mut violations = 0u64;
    for (name, roles, wdl) in &fams {
        if !name.starts_with("F2a") && !name.starts_with("F3a") {
            continue;
        }
        let is_q = name.starts_with("F2a");
        let piece_kind = if is_q { Kind::Q } else { Kind::R };
        let fam = Family {
            name: name.clone(),
            roles: roles.clone(),
            constrain: vec![None; roles.len()],
            size: wdl.len(),
            wdl: Vec::new(),
            outdeg: Vec::new(),
            solved: true,
        };
        let strong = roles.iter().position(|r| r.1 == piece_kind && r.0 == Color::W).unwrap();
        let weak_king = roles.iter().position(|r| r.1 == Kind::K && r.0 == Color::B).unwrap();
        let strong_king = roles.iter().position(|r| r.1 == Kind::K && r.0 == Color::W).unwrap();
        for idx in 0..wdl.len() {
            let v = wdl[idx];
            if v == INVALID {
                continue;
            }
            let (squares, stm) = fam.decode(idx);
            if stm == Color::W {
                // Strong side to move: theory says always a win
                if v != WIN {
                    violations += 1;
                    if violations < 20 {
                        eprintln!("VIOLATION {name} idx {idx} stm=W value {v} squares {squares:?}");
                    }
                }
                continue;
            }
            // Lone king to move: draw iff stalemated now or the piece
            // is immediately capturable (adjacent, undefended)
            let occ = build_occ(roles.len(), &squares);
            let bk = squares[weak_king];
            let in_check = attacked(&occ, roles, &squares, bk, Color::W);
            let moves = gen_legal(&fam, &squares, stm);
            let stalemate = moves.is_empty() && !in_check;
            let psq = squares[strong];
            let df = (bk % 8 - psq % 8).abs();
            let dr = (bk / 8 - psq / 8).abs();
            let adjacent = df.max(dr) == 1;
            let wk = squares[strong_king];
            let defended = {
                let df2 = (wk % 8 - psq % 8).abs();
                let dr2 = (wk / 8 - psq / 8).abs();
                df2.max(dr2) == 1
            };
            let capturable = adjacent && !defended;
            let expect = if stalemate || capturable { DRAW } else { LOSS };
            if v != expect {
                violations += 1;
                if violations < 20 {
                    eprintln!(
                        "VIOLATION {name} idx {idx} stm=B value {v} expect {expect} squares {squares:?} stalemate {stalemate} capturable {capturable}"
                    );
                }
            }
            if v == WIN {
                violations += 1;
                eprintln!("VIOLATION {name} idx {idx}: lone king wins?!");
            }
        }
        eprintln!("validated {name}");
    }
    eprintln!("total violations: {violations}");
    if violations > 0 {
        std::process::exit(1);
    }
}

fn main() {
    let arg = std::env::args().nth(1).unwrap_or_default();
    match arg.as_str() {
        "solve" => solve_all(),
        "solve_small" => solve_small(),
        "query" => query(),
        "debug" => debug(),
        "validate" => validate(),
        _ => {
            eprintln!("usage: retro_oracle solve|solve_small|query|debug|validate");
            std::process::exit(2);
        }
    }
}
