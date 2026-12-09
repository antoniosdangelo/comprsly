//! The OS spell checker. Windows: the same ISpellChecker Notepad and Edge use,
//! one per thread because it is an apartment-bound COM object. Other systems:
//! none yet, so only the wiki and the hand table catch spelling there.

/// A misspelled word: character start and end, the word, and up to 3 suggestions.
pub type Flag = (usize, usize, String, Vec<String>);

pub trait Speller {
    fn check(&self, text: &str) -> Vec<Flag>;
    /// True when the checker finds nothing at all to say about this one word.
    fn is_correct(&self, word: &str) -> bool;
}

/// The OS checker, or None when this system has none or it fails to start.
pub fn os() -> Option<&'static dyn Speller> {
    #[cfg(windows)]
    {
        static W: win::Windows = win::Windows;
        if win::with_checker(|_| ()).is_some() {
            return Some(&W);
        }
    }
    None
}

#[cfg(windows)]
mod win {
    use super::{Flag, Speller};
    use std::cell::{OnceCell, RefCell};
    use std::collections::HashMap;
    use std::mem::ManuallyDrop;
    use windows::core::{PCWSTR, PWSTR};
    use windows::Win32::Globalization::*;
    use windows::Win32::System::Com::*;

    thread_local! {
        // Never released: releasing it in the thread-exit destructor deadlocks the process at exit.
        static CHECKER: OnceCell<Option<ManuallyDrop<ISpellChecker>>> = const { OnceCell::new() };
        // Each miss is a COM round trip and the rules ask about the same words on every keystroke.
        static CORRECT: RefCell<HashMap<String, bool>> = RefCell::new(HashMap::new());
    }
    const CORRECT_MAX: usize = 4000;

    fn create() -> Option<ISpellChecker> {
        unsafe {
            let _ = CoInitializeEx(None, COINIT_APARTMENTTHREADED);
            let factory: ISpellCheckerFactory = CoCreateInstance(&SpellCheckerFactory, None, CLSCTX_INPROC_SERVER).ok()?;
            factory.CreateSpellChecker(windows::core::w!("en-US")).ok()
        }
    }

    pub fn with_checker<R>(f: impl FnOnce(&ISpellChecker) -> R) -> Option<R> {
        CHECKER.with(|c| c.get_or_init(|| create().map(ManuallyDrop::new)).as_deref().map(f))
    }

    fn wide(s: &str) -> Vec<u16> {
        s.encode_utf16().chain([0]).collect()
    }

    unsafe fn take(p: PWSTR) -> String {
        let s = p.to_string().unwrap_or_default();
        CoTaskMemFree(Some(p.0 as _));
        s
    }

    pub struct Windows;

    impl Speller for Windows {
        fn is_correct(&self, word: &str) -> bool {
            if word.is_empty() {
                return false;
            }
            if let Some(hit) = CORRECT.with(|m| m.borrow().get(word).copied()) {
                return hit;
            }
            let w = wide(word);
            // A COM failure is not a verdict on the word, so only real answers are cached.
            let answer = with_checker(|c| unsafe {
                let errors = c.Check(PCWSTR(w.as_ptr())).ok()?;
                let mut e = None;
                if errors.Next(&mut e).is_err() {
                    return None;
                }
                Some(e.is_none())
            })
            .flatten();
            if let Some(ok) = answer {
                CORRECT.with(|m| {
                    let mut m = m.borrow_mut();
                    if m.len() >= CORRECT_MAX {
                        m.clear();
                    }
                    m.insert(word.to_string(), ok);
                });
            }
            answer.unwrap_or(false)
        }

        fn check(&self, text: &str) -> Vec<Flag> {
            // UTF-16 index -> character index.
            let mut u16_to_char = vec![];
            for (i, ch) in text.chars().enumerate() {
                for _ in 0..ch.len_utf16() {
                    u16_to_char.push(i);
                }
            }
            u16_to_char.push(text.chars().count());
            let chars: Vec<char> = text.chars().collect();
            let w = wide(text);
            with_checker(|c| unsafe {
                let mut out = vec![];
                let Ok(errors) = c.Check(PCWSTR(w.as_ptr())) else { return out };
                loop {
                    let mut e = None;
                    if errors.Next(&mut e).is_err() {
                        break;
                    }
                    let Some(e) = e else { break };
                    let action = e.CorrectiveAction().unwrap_or(CORRECTIVE_ACTION_NONE);
                    if action != CORRECTIVE_ACTION_GET_SUGGESTIONS && action != CORRECTIVE_ACTION_REPLACE {
                        continue;
                    }
                    let (Ok(s16), Ok(l16)) = (e.StartIndex(), e.Length()) else { continue };
                    let (s16, l16) = (s16 as usize, l16 as usize);
                    if s16 + l16 >= u16_to_char.len() {
                        continue;
                    }
                    let (s, end) = (u16_to_char[s16], u16_to_char[s16 + l16]);
                    let word: String = chars[s..end].iter().collect();
                    let mut sugg = vec![];
                    if action == CORRECTIVE_ACTION_REPLACE {
                        if let Ok(p) = e.Replacement() {
                            sugg.push(take(p));
                        }
                    }
                    if sugg.is_empty() {
                        let ww = wide(&word);
                        if let Ok(en) = c.Suggest(PCWSTR(ww.as_ptr())) {
                            while sugg.len() < 3 {
                                let mut item = [PWSTR::null()];
                                let mut got = 0u32;
                                if en.Next(&mut item, Some(&mut got)).is_err() || got == 0 || item[0].is_null() {
                                    break;
                                }
                                sugg.push(take(item[0]));
                            }
                        }
                    }
                    if !sugg.is_empty() {
                        out.push((s, end, word, sugg));
                    }
                }
                out
            })
            .unwrap_or_default()
        }
    }
}
