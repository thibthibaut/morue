use super::piece::Kind;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Move {
    start: i32,
    target: i32,
    promotion: Option<Kind>, //FIXME: `Kind` allows some impossible promotions
}

impl Move {
    pub fn new(start: i32, target: i32) -> Self {
        Move {
            start,
            target,
            promotion: None,
        }
    }

    pub fn with_promotion(start: i32, target: i32, kind: Kind) -> Self {
        Move {
            start,
            target,
            promotion: Some(kind),
        }
    }

    pub fn start(&self) -> i32 {
        self.start
    }

    pub fn target(&self) -> i32 {
        self.target
    }

    pub fn promotion(&self) -> Option<Kind> {
        self.promotion
    }
}
