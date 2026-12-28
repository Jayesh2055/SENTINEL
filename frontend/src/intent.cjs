"use strict";

// Browser-safe, instant suggestions only. Never send drafts to a model as the user types.
const isDeck = (file) => /\.(pptx?|odp|pdf)$/i.test(file.name);
const scoped = (text) => /\b(?:slides?|pages?)\s*#?\s*\d/i.test(text);
const exact = (text) => /\b(?:verbatim|word for word|exact (?:wording|quotes?|lines?|text)|quote (?:the|this|that|from)|source extracts?)\b/i.test(text);
function wantsNotes(text) {
  return !scoped(text) &&
    (/\b(?:make|give|prepare|generate|write|create|provide|take|produce)\b.{0,60}\bnotes\b|\b(?:study|revision|lecture|slide.by.slide) notes\b|^notes[.!? ]*$|\bsummari[sz]e (?:this |the |my |entire |whole |all )*(?:pptx?|slides?|presentation|deck|file|pdf)\b/i.test(text));
}

// Whole-deck questions need ordered coverage. Keep topic and numbered slide
// questions on the narrower evidence search path.
function wantsOverview(text) {
  if (scoped(text) || exact(text) || wantsNotes(text)) return false;
  const q = text.trim().replace(/\s+/g, " ");
  return /\b(?:explain(?: to me| me)?|walk me through|teach me|break down|help me understand|go through|give me (?:an? )?overview of) (?:(?:this|my|the|these|entire|whole|all|of|attached|uploaded|each|every) )*(?:pptx?|powerpoint|presentation|deck|slides?|pdf|document|file)\b/i.test(q)
    || /\bwhat(?:'s| is| are) (?:this|the|these|my) (?:pptx?|presentation|deck|slides?|pdf|file) (?:all )?about\b/i.test(q);
}

function suggestion(text, files = []) {
  const q = text.trim().slice(0, 500);
  if (!q || files.some(f => f.visual)) return "";
  const visuals = /\b(?:scan|read|interpret|explain|analy[sz]e|describe|inspect|transcribe)\b.{0,55}\b(?:diagrams?|charts?|handwrit(?:ing|ten)|visuals?|flowcharts?)\b/i.test(q);
  if (visuals && (files.some(f => isDeck(f) && !/\b[1-9]\d* visually scanned/.test(f.meta)) ||
      (!files.length && /\b(?:scan|slide[s]?|pptx?|presentation|pdf|deck|pages?)\b/i.test(q)))) return "scan";
  if (files.length || /^(?:how (?:do|can|to)|what is|can I|how would I)\b.*\ban? (?:photo|picture|image|screenshot|file|pdf|pptx?|slide|presentation|deck|document)\b/i.test(q)) return "";
  if (/\b(?:this|my|the|attached|these|uploaded|an?)\s+(?:photos?|pictures?|images?|screenshots?)\b/i.test(q)) return "photo";
  if (/\b(?:this|my|these|above|earlier|previous|that|attached|uploaded|the|an?)\s+(?:files?|pdf|pptx?|slides?|presentation|deck|documents?)\b/i.test(q) || scoped(q)) return "doc";
  return "";
}

function taskHint(text, files = []) {
  const q = text.trim().slice(0, 500);
  if (!q) return "";
  if (files.length === 1 && isDeck(files[0]) && wantsOverview(q)) return "Explanation";
  if (files.length && exact(q)) return "Source extracts";
  if (/\b(?:translate|translation|traducir|anuvad)\b/i.test(q)) return "Translation";
  if (/\b(?:debug|traceback|syntaxerror|typeerror|exception|stack trace|fix (?:this |the |my )?(?:bug|error|code))\b/i.test(q)) return "Debugging";
  if (/\b(?:code|coding|programming|javascript|typescript|python|sql query|regex)\b|\b(?:function|def)\s+\w+\s*\(|[{][\s\S]*[;][\s\S]*[}]|^\x60{3}/im.test(q)) return "Coding";
  if (/\b(?:rewrite|rephrase|proofread|grammar|polish|shorten|make (?:this|it) (?:sound |more )?(?:professional|formal|shorter|clearer|polite|friendly|casual))\b/i.test(q)) return "Editing";
  if (/\b(?:quiz|flashcards?|practice questions?)\b/i.test(q)) return "Study help";
  if (wantsNotes(q) && files.length === 1 && isDeck(files[0])) return "Study notes";
  if (/\b(?:summari[sz]e|summary|tldr|tl;dr|key points|recap|condense)\b/i.test(q)) return "Summary";
  if (/\b(?:write|draft|compose|email|essay|poem|letter|story)\b/i.test(q)) return "Writing";
  if (/\b(?:brainstorm|suggest ideas|come up with|ideas for)\b/i.test(q)) return "Brainstorming";
  if (/\b(?:plan|itinerary|timetable|schedule|roadmap)\b/i.test(q)) return "Planning";
  if (/\b(?:calculate|solve|equation|simplify|integrate)\b|\d\s*[-+*/×÷]\s*\d/i.test(q)) return "Math";
  if ((files.length && files.every(f => f.visual)) || suggestion(q, files) === "photo") return "Photo analysis";
  if (/\b(?:explain|teach|walk me through|how does|why does)\b/i.test(q)) return "Explanation";
  return "";
}

module.exports = { isDeck, scoped, exact, wantsNotes, wantsOverview, suggestion, taskHint };
