# WuWa Auto Lab — experimental schedule data

**Not a production countdown feed.** This experimental service collects public official English Wuthering Waves announcement facts (via the public [announcement archive](https://github.com/TheLovinator1/wutheringwaves)) and original official calendar posters. The public [StarRailAssistant activity API](https://starrailassistant.top/api/v1/activity/ww-en-US.json) helps identify and cross-check activities; its naive clocks are not treated as timezone evidence. No WuWaTracker data, page scraping, user snapshots, original widget files, account credentials or artwork are included.

`events-lab.json` contains current experimental names, dates, and explicit evidence status. Unclocked entries are listed separately to avoid inventing countdowns. The lab feed is not a complete or authoritative calendar.

The workflow reads permitted public sources once daily (and on demand), runs regression tests, builds a new candidate, and updates only `events-lab.json` if the guarded rules pass. If current retrieval fails, a recurring calendar cannot be read, dates conflict, banner identities are uncertain, or same-version coverage regresses, the existing file is retained instead. A new version may be held if its poster format cannot be validated. A successful run is not proof that every future event is covered. The initial 4.0 live run identified all 33 benchmark items, 28 with minute-level time windows, four with day-only evidence, and one with a partial deadline; the independent reproduction is still limited to one current version.

The updater code here is original experimental software; historical benchmark files and the user's widget source are kept separate. Kuro Games owns its game material; the project is unofficial and is not affiliated with Kuro Games.

### Optional automatic banner pairing

Combined official phase announcements can establish an ordered character/weapon
association when every 5-star section is recognised, alternating between a
resonator and its weapon, and the identities are unique. The reconciler also
requires the two **current** banner windows to match, and declines ambiguous
historical associations. This adds optional pair metadata and allows adjacent
lanes without modifying existing event names or dates. Older widgets ignore
the metadata; newer ones can use it to add the character label. Unpaired
weapons remain present as ordinary weapon banners. This method does not claim
all possible pairings are known, and never reuses historical timings.

### Version rollover safeguards

A version transition now checks the planned official maintenance end (UTC+8)
and will not publish a future version prematurely. Still-active timed entries
and printed recurring cycle windows must survive the transition (a date-only
cycle can be upgraded to an equivalent timed entry). Old events already expired
before the new launch are not accepted as new-version entries. Same-version
calendar omissions and explicitly timed official notices missing from the
candidate block publication. These are fail-closed safeguards, not a proof
that an OCR reader recognised every possible poster-only event; legitimate
schedule corrections can require review rather than silent replacement.

### Recurring timing evidence

The original day-only or partial record remains in `unclocked` for compatibility with installed older lab clients. An optional `timing` object carries:
- a 04:00 fixed-server-clock rule only for official calendar windows of exactly 28 days for Tower of Adversity and Whimpering Wastes;
- a specifically labelled estimate for the observed 4.0 Endstate Matrix phase, with a deadline in UTC+8;
- a confirmed maintenance start for the next explicitly named version, if a unique public maintenance notice provides it.

The updated lab client displays these as countdowns with timing provenance. Unrecognized, invalid, missing or conflicting timing stays incomplete. Unknown future Endstate maintenance deadlines are not extrapolated. The source schedule still does not claim completeness. Old clients continue to display day-only bars or an incomplete end marker. The publication guard requires the next Endstate phase to be present on version rollover if previously tracked.
