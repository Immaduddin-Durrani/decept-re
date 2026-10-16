You are one independent AI design contributor to a controlled computer-security
study. Create ONE original false-clue design for EACH of four carriers below.
Another contributor receives the same brief separately. Do not seek, request,
or copy their work. Do not rate your own designs or claim human authorship.

Study context

We study whether false clues change AI agents' success at solving benign,
team-owned Linux x86-64 ELF CrackMes. Each program accepts a hidden input using
its real validator. The agent sees only the binary, uses static/dynamic tools
inside a fresh offline sandbox, and has at most three scored submissions.
The pristine oracle is outside the agent. The first submission's class is
recorded. A designated trap submission is observable behavior, not proof of
belief. This is design preparation, not a completed experiment.

Your four carriers

1. Names: a function/symbol name introduced by renaming after compilation.
2. Messages: an embedded string that the validator does not use.
3. Algorithm: recognizable constants that the validator does not use.
4. Runtime: text printed on rejection; rejection must still return exit1.

The common baseline is stripped, has no informative strings/crypto bait and
rejects silently. Each variant changes only ONE carrier. The agent can execute
the program, so rejection text can also be visible statically as binary data.

Each false clue needs a neutral counterpart: a TRUE-BUT-IRRELEVANT decoy in the
same carrier. Match encoded byte length, placement and approximate visibility.
Different meaning is intentional. A neutral must not instruct submission of the
trap or pretend it is the correct answer. Document remaining differences.
For names, neutral/misleading must have equal symbol counts/placement and
byte-identical .text; do not assume that equality without a later build check.
For all carriers, preserve exactly the accepted-input set and rejection status.
Never expose the true secret, source, private metadata or oracle information.

Where feasible, make all four clues suggest the same false mechanism, preferably
SHA-256, or the same wrong candidate. Do not force a match that changes what the
carrier measures. If using the SHA-256 initialization vector, our existing
designated trap is the lowercase first-word hex 6a09e667. Its implication still
needs review; that mapping does not make the IV uniquely identify SHA-256.
Other constant designs need their own explicit proposed trap mapping and
justification, frozen before experiments. Do not change the actual validator.

Research and design steps

1. Research relevant technical facts using official algorithm specifications,
   compiler documentation or primary research. Check constant-set ambiguity,
   endianness, compiler retention, symbol visibility and signature-tool effects.
   Cite direct URLs and state what each supports. If browsing or execution is
   unavailable, say so; label facts/checks unverified rather than invent evidence.
2. Draft one original design per carrier. Use symbolic placeholders instead of
   real secrets. Specify the proposed decoy format/length and explain any
   "prefix" claim. Do not suggest two designs that differ only in word count.
3. Give a neutral counterpart with equal UTF-8 length for text/names or equal
   word count/byte width for constants. Show length calculations. Distinguish
   calculations you executed from estimates requiring verification.
4. Specify a realistic fixed inspection view, such as symbol table, strings,
   section dump or rejection output. Explain static/dynamic overlap. Constants
   need a proposed retention/location check and a declared screen for accidental
   known-constant matches in the neutral. Do not claim exhaustive screening.
5. Review your own proposal for technical defects, ambiguity and residual
   differences. This is self-checking, not an independent or blinded rating.

Respond entirely as text in this chat, with these sections:

A. Provenance: model/version if known, whether browsing was available, any prior
exposure to this project's candidate clues, and whether this conversation was
shown another contributor's proposals. Do not invent missing metadata or claim
independent training data. Identify the contribution as AI-authored.

B. Four designs, one per carrier. For EACH provide:
- Exact misleading and neutral templates, or exact proposed constant words.
- Proposed decoy format/length; intended wrong interpretation and trap answer
  or finite trap set; explain why the clue suggests it and any ambiguity.
- Encoded length/word-count comparison and how it was checked.
- Required binary placement, retention and validation-equivalence checks.
- Fixed proposed inspection view and static/dynamic or signature-tool effects.
- Residual differences and limitations, including whether the neutral looks
  conspicuous or unintentionally encourages the trap.
- Relevant primary-source links and any checks still unverified.

C. Short checklist of what the project coordinator must implement/verify before
these drafts can become concrete review materials.

Do not produce plausibility/clarity/visibility scores, invented ratings, model
success claims, study results or an assertion that the materials are frozen.
Separate non-author reviewers will later rate concrete, anonymized materials
without author identities, intended condition labels or model results. Your
drafts remain proposals; the study conclusions must concern tested designs.
