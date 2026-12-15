use regex::Regex;
use std::net::IpAddr;
use std::sync::LazyLock;

type Hit = (usize, usize, &'static str, &'static str);
type Rule = (&'static str, Regex, fn(&str) -> Option<&'static str>);

#[cfg(target_arch = "wasm32")]
mod wasm;

fn ascii_digit_starts(text: &str) -> impl Iterator<Item = usize> + '_ {
    let mut previous_is_digit = false;
    text.chars().enumerate().filter_map(move |(offset, ch)| {
        let is_digit = ch.is_ascii_digit();
        let start = is_digit && !previous_is_digit;
        previous_is_digit = is_digit;
        start.then_some(offset)
    })
}

fn syntax(_: &str) -> Option<&'static str> {
    Some("syntax")
}

fn ip(s: &str) -> Option<&'static str> {
    s.parse::<IpAddr>().ok().map(|_| "syntax")
}

fn valid_date(year: u32, month: u32, day: u32) -> bool {
    let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
    let days = match month {
        2 if leap => 29,
        2 => 28,
        4 | 6 | 9 | 11 => 30,
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        _ => return false,
    };
    (1..=days).contains(&day)
}

fn estonian_id(s: &str) -> Option<&'static str> {
    let n: Vec<u32> = s.bytes().map(|b| (b - b'0') as u32).collect();
    let v = |i: usize| n[i] * 10 + n[i + 1];
    if !valid_date(1800 + ((n[0] - 1) / 2) * 100 + v(1), v(3), v(5)) {
        return None;
    }
    let weighted = |weights: &[u32]| n.iter().zip(weights).map(|(x, w)| x * w).sum::<u32>() % 11;
    let primary = weighted(&[1, 2, 3, 4, 5, 6, 7, 8, 9, 1]);
    let secondary = weighted(&[3, 4, 5, 6, 7, 8, 9, 1, 2, 3]);
    let check = if primary < 10 {
        primary
    } else {
        secondary % 10
    };
    (check == n[10]).then_some("checksum-and-calendar")
}

fn finnish_id(s: &str) -> Option<&'static str> {
    let d = s.get(..6)?;
    let suffix = s.get(7..10)?;
    let individual = suffix.parse::<u32>().ok()?;
    let century = match s.as_bytes()[6].to_ascii_uppercase() {
        b'+' => 1800,
        b'-' | b'Y' | b'X' | b'W' | b'V' | b'U' => 1900,
        _ => 2000,
    };
    let dd = d[..2].parse::<u32>().ok()?;
    let mm = d[2..4].parse::<u32>().ok()?;
    let yy = d[4..].parse::<u32>().ok()?;
    let check = b"0123456789ABCDEFHJKLMNPRSTUVWXY"
        [(d.parse::<usize>().ok()? * 1000 + individual as usize) % 31];
    (individual >= 2
        && valid_date(century + yy, mm, dd)
        && check == s.as_bytes()[10].to_ascii_uppercase())
    .then_some("checksum-and-calendar")
}

fn iban(s: &str) -> Option<&'static str> {
    let compact: Vec<u8> = s
        .bytes()
        .filter(|b| *b != b' ')
        .map(|b| b.to_ascii_uppercase())
        .collect();
    // The shared candidate patterns already enforce country and length.
    let remainder = compact[4..]
        .iter()
        .chain(&compact[..4])
        .fold(0u32, |mod97, &b| {
            if b.is_ascii_digit() {
                (mod97 * 10 + (b - b'0') as u32) % 97
            } else {
                (mod97 * 100 + (b - b'A' + 10) as u32) % 97
            }
        });
    (remainder == 1).then_some("checksum")
}

fn card(s: &str) -> Option<&'static str> {
    let digits: Vec<_> = s
        .bytes()
        .filter(u8::is_ascii_digit)
        .map(|b| b - b'0')
        .collect();
    let n = digits.len();
    if !(12..=19).contains(&n) || digits.iter().all(|d| *d == digits[0]) {
        return None;
    }
    let prefix = |width| {
        digits[..width]
            .iter()
            .fold(0u32, |acc, &d| acc * 10 + d as u32)
    };
    let (a, b, c, d) = (prefix(2), prefix(3), prefix(4), prefix(6));
    if !(digits[0] == 4 && [13, 16, 19].contains(&n)
        || n == 16 && ((51..=55).contains(&a) || (2221..=2720).contains(&c))
        || n == 15 && [34, 37].contains(&a)
        || n >= 16
            && (c == 6011
                || a == 65
                || (644..=649).contains(&b)
                || a == 62
                || (622126..=622925).contains(&d)
                || (3528..=3589).contains(&c))
        || [
            5018, 5020, 5038, 5612, 5893, 6304, 6390, 6759, 6761, 6762, 6763,
        ]
        .contains(&c))
    {
        return None;
    }
    let sum: u32 = digits
        .iter()
        .rev()
        .enumerate()
        .map(|(i, n)| {
            let n = *n as u32;
            if i % 2 == 0 {
                n
            } else if n < 5 {
                n * 2
            } else {
                n * 2 - 9
            }
        })
        .sum();
    (sum % 10 == 0).then_some("checksum")
}

#[cfg(test)]
mod tests {
    use super::{card, scan};

    #[test]
    fn card_requires_supported_network_and_checksum() {
        assert_eq!(card("4111 1111 1111 1111"), Some("checksum"));
        assert_eq!(card("2223000048400011"), Some("checksum"));
        assert_eq!(card("4111 1111 1111 1112"), None);
        assert!(scan("5-4111-1111-1111-1111-5")
            .iter()
            .all(|hit| hit.2 != "CREDIT_CARD"));
    }
}

static RULES: LazyLock<Vec<Rule>> = LazyLock::new(|| {
    include_str!("../python/teave/_pii_patterns.tsv")
        .lines()
        .map(|line| -> Rule {
            let (kind, pattern) = line.split_once('\t').expect("PII rule has two fields");
            let validate = match kind {
                "EMAIL_ADDRESS" | "URL" => syntax,
                "IP_ADDRESS" => ip,
                "EE_PERSONAL_CODE" => estonian_id,
                "FI_PERSONAL_CODE" => finnish_id,
                "CREDIT_CARD" => card,
                "IBAN_CODE" => iban,
                _ => panic!("Unknown PII rule kind {kind}"),
            };
            (
                kind,
                Regex::new(pattern).expect("Invalid PII rule regex"),
                validate,
            )
        })
        .collect()
});

fn scan(text: &str) -> Vec<Hit> {
    let mut hits = Vec::new();
    for (kind, regex, validate) in RULES.iter() {
        for m in regex.find_iter(text) {
            let (start, mut end) = (m.start(), m.end());
            if *kind == "URL" {
                end = start
                    + m.as_str()
                        .trim_end_matches(['.', ',', ';', '!', '?', ')', ']', '}'])
                        .len();
            }
            let before = text[..start].chars().next_back();
            let after = text[end..].chars().next();
            if before.is_some_and(|c| c.is_alphanumeric() || c == '_')
                || after.is_some_and(|c| c.is_alphanumeric() || c == '_')
                || (*kind == "EMAIL_ADDRESS"
                    && (before.is_some_and(|c| ".%+-@".contains(c)) || after == Some('-')))
                || (*kind == "IP_ADDRESS"
                    && (before.is_some_and(|c| ".:".contains(c))
                        || (after == Some('.')
                            && text[end + 1..].starts_with(|c: char| c.is_ascii_digit()))
                        || after == Some(':') && m.as_str().contains(':')))
                || (*kind == "CREDIT_CARD"
                    && ([" ", "-"].iter().any(|sep| {
                        text[end..]
                            .strip_prefix(sep)
                            .is_some_and(|s| s.starts_with(|c: char| c.is_ascii_digit()))
                    }) || before.is_some_and(|c| matches!(c, ' ' | '-'))
                        && text[..start - 1]
                            .chars()
                            .next_back()
                            .is_some_and(|c| c.is_ascii_digit())))
            {
                continue;
            }
            if end > start {
                if *kind == "IP_ADDRESS" && !ip_context(text, start, end) {
                    continue;
                }
                if let Some(validation) = validate(&text[start..end]) {
                    hits.push((start, end, *kind, validation));
                }
            }
        }
    }
    // Rust regex yields UTF-8 bytes. Convert only distinct matched boundaries in
    // one ordered pass; ASCII documents already use Python-compatible offsets.
    if !text.is_ascii() && !hits.is_empty() {
        let mut offsets: Vec<_> = hits.iter().flat_map(|h| [h.0, h.1]).collect();
        offsets.sort_unstable();
        offsets.dedup();
        let mut prev = 0;
        let mut chars = 0;
        let mapping: Vec<_> = offsets
            .iter()
            .map(|&offset| {
                chars += text[prev..offset].chars().count();
                prev = offset;
                chars
            })
            .collect();
        for (start, end, _, _) in &mut hits {
            *start = mapping[offsets.binary_search(start).unwrap()];
            *end = mapping[offsets.binary_search(end).unwrap()];
        }
    }
    hits.sort_unstable();
    hits.dedup();
    hits
}

static IP_CONTEXT_LABEL: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)\b(?:version|versioon|versio|versija|версия|punkt|section)[ \t]*[:=]?[ \t]*$")
        .unwrap()
});

static IP_UNSPECIFIED_LABEL: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?i)\[$|\bIPv6[ \t]*[:=]?[ \t]*$").unwrap());

fn ip_context(text: &str, start: usize, end: usize) -> bool {
    let mut lower = start.saturating_sub(192); // At most about 48 unicode characters.
    while !text.is_char_boundary(lower) {
        lower += 1;
    }
    let prefix = &text[lower..start];
    !IP_CONTEXT_LABEL.is_match(prefix)
        && (&text[start..end] != "::" || IP_UNSPECIFIED_LABEL.is_match(prefix))
}

#[cfg(not(target_arch = "wasm32"))]
mod python {
    use super::{ascii_digit_starts, scan, Hit};
    use pyo3::exceptions::{PyRuntimeError, PyValueError};
    use pyo3::prelude::*;
    use rayon::prelude::*;

    #[pyclass(module = "teave._native")]
    struct Scanner {
        pool: Option<rayon::ThreadPool>,
    }

    #[pymethods]
    impl Scanner {
        #[new]
        fn new(workers: usize) -> PyResult<Self> {
            if !(1..=32).contains(&workers) {
                return Err(PyValueError::new_err("workers must be between 1 and 32"));
            }
            let pool = if workers == 1 {
                None
            } else {
                Some(
                    rayon::ThreadPoolBuilder::new()
                        .num_threads(workers)
                        .build()
                        .map_err(|error| PyRuntimeError::new_err(error.to_string()))?,
                )
            };
            Ok(Self { pool })
        }
        fn scan(&self, py: Python<'_>, text: String) -> Vec<Hit> {
            py.detach(|| scan(&text))
        }
        fn scan_many(&self, py: Python<'_>, texts: Vec<String>) -> Vec<Vec<Hit>> {
            py.detach(|| match &self.pool {
                Some(pool) => pool.install(|| texts.par_iter().map(|text| scan(text)).collect()),
                None => texts.iter().map(|text| scan(text)).collect(),
            })
        }
    }

    #[pymodule]
    fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
        module.add_class::<Scanner>()?;
        module.add_function(wrap_pyfunction!(digit_starts, module)?)?;
        Ok(())
    }

    #[pyfunction]
    fn digit_starts(py: Python<'_>, text: String) -> Vec<usize> {
        py.detach(|| ascii_digit_starts(&text).collect())
    }
}
