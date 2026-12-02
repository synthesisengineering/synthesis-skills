"""The brief pipeline's two reviews: each finding reproduced before its fix.

R13 (2026-11-30, the principal's request through the operations seat), requirements 3 to 9. An independent review of
`brief.py`, the linter's share check and `meeting_briefs.py --store` reproduced twelve defects and found two more by
reading: a pack whose records left its readers or changed their kind still read current and could be shared; a pack's
readers, and the principal's own brief, could be changed in place; restricted matter reached a mixed room through its
item, an action's words or a guest with no address; an approved action could be changed and then sent; two meetings of
one title on one day closed into one record; a meeting moved to another day lost its brief to the day-start; a capture
corrected to come from a summary kept its quote; two meetings carrying one commitment id into one meeting overwrote each
other; a room's pack stayed out of date after a meeting change it does not show; a brief written again with nothing new
voided the checks made of it; converting an older pack dropped body lines; an update cut off after its file was written
could never be finished; a past meeting kept the status waiting forever; and a loop could be carried into a second next
meeting.

The second review reproduced six more: a pack written for the room took its readers from the calendar at every write;
an approval named no version, so a pack written again carried the old approval; a meeting that had met took its
waiting sends and approvals out of the status; a restricted word in what the script writes of a record held every
later write back; the status compared no action, dependency, carried loop, search or overlapping meeting; and a second
deliverable for the principal was taken by the day-start for the brief. It also found the status's next check blind to
the brief's own checks. Every person, meeting and figure here is invented. Committed before the fixes.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from test_brief import (ACCOUNT, AIMS, BRIEF, KEY, OCC, PRICING, READINESS, SCRIPTS, Desk, at, calendar_read, event, me, one, person,
                        refreshed)

VENDOR = event("vr-1", "Vendor renewal", "2026-12-10", "11:00", "11:45", me(), person("Jordan Rivers"), person("Sam Taylor"),
               person("Lee Park", domain="vendor.example"))
VR = f"{ACCOUNT}|vr-1"
FALCON = ("--subject", "falcon", "--terms", "Falcon,the acquisition", "--people", "jordan@example.com,sam@example.com",
          "--source", "the general counsel's note, 2026-12-01: 'Falcon stays with the steering group'")


def vendor_desk(tmp_path: Path) -> Desk:
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(VENDOR), "2026-12-09T18:00", trigger="day-close")
    desk.json(READINESS, "discover", "--now", "2026-12-09T18:01")
    desk.json(READINESS, "promise", "--key", VR, "--artifact", "vendor-pack", "--to", "the renewal call",
              "--source", "Lee Park's invitation, 2026-12-05", "--now", "2026-12-09T18:02")
    refreshed(desk, VR, "2026-12-09T20:55", sweep="2026-12-09T18:00", read="2026-12-09T20:50")
    return desk


def test_a_pack_goes_out_of_date_when_a_record_leaves_its_readers_or_changes_its_kind_and_is_shared_only_when_current(tmp_path):
    """Finding 1: only a fact's words and source and a source's supports were compared, so a record moved out of the
    readers' scope or corrected in kind left the pack current, and it could be shared as it stood."""
    desk, now = vendor_desk(tmp_path), ("--now", "2026-12-09T21:00")
    budget = ("--id", "budget", "--kind", "document", "--supports", "the 2027 software budget", "--read-at", "2026-12-09T20:41",
              "--account", ACCOUNT)
    ceiling = ("--id", "ceiling", "--item", "renew", "--says", "the budget holds $44,000 for this line", "--source", "budget")
    desk.brief("source", "--key", VR, *budget, "--scope", "room", *now)
    desk.brief("item", "--key", VR, "--id", "renew", "--question", "Renew for 2027?", "--decider", "Jordan Rivers",
               "--due", "2026-12-10T11:00", "--needs", "acceptance", "--scope", "room", "--inferred", *now)
    desk.brief("fact", "--key", VR, *ceiling, "--kind", "acceptance", "--scope", "room", *now)
    room = Path(desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--for", "room", "--now", "2026-12-09T21:05")["path"])
    assert "$44,000" in room.read_text(encoding="utf-8")
    desk.brief("source", "--key", VR, *budget, "--scope", "internal", "--now", "2026-12-09T21:10")
    desk.brief("fact", "--key", VR, *ceiling, "--kind", "acceptance", "--scope", "internal", "--now", "2026-12-09T21:10")
    pack = one(desk.status("2026-12-09T21:11", "--key", VR)["briefs"], artifact="vendor-pack")
    assert pack["evidence"] == "changed" and any(c["id"] == "ceiling" for c in pack["changes"])
    share = ("--key", VR, "--artifact", "vendor-pack", "--id", "share-room", "--kind", "share", "--to", "lee@vendor.example",
             "--what", "Attach the pack to the invitation", "--deadline", "2026-12-10T08:30", "--state", "staged", "--now", "2026-12-09T21:12")
    desk.refused("action", *share, word="write it again")
    desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--now", "2026-12-09T21:13")
    assert "$44,000" not in room.read_text(encoding="utf-8")
    desk.brief("action", *share)

    private = Path(desk.brief("write", "--key", VR, "--purpose", "Renew within the budget.", "--ask", "Jordan's yes.",
                              "--now", "2026-12-09T21:20")["path"])
    assert "renew:" not in private.read_text(encoding="utf-8").split("## Evidence")[0]   # answered, so not under Open
    desk.brief("fact", "--key", VR, *ceiling, "--kind", "proposal", "--now", "2026-12-09T21:25")
    brief = one(desk.status("2026-12-09T21:26", "--key", VR)["briefs"], artifact="pack")
    assert brief["evidence"] == "changed" and one(brief["changes"], id="ceiling")["fields"] == ["kind"]


def test_a_brief_keeps_its_one_reader_and_a_pack_the_readers_it_was_written_for(tmp_path):
    """Finding 2: `--for` re-targeted a written file, the principal's own brief included."""
    desk = vendor_desk(tmp_path)
    desk.refused("write", "--key", VR, "--for", "room", "--now", "2026-12-09T21:00", word="principal")
    desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--for", "room", "--now", "2026-12-09T21:05")
    desk.refused("write", "--key", VR, "--artifact", "vendor-pack", "--for", "jordan@example.com,sam@example.com",
                 "--now", "2026-12-09T21:06", word="room")
    desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--for", "room", "--now", "2026-12-09T21:07")


STEERING = event("st-1", "Steering review", "2026-12-11", "09:00", "09:45", me(), person("Jordan Rivers"), person("Sam Taylor"),
                 {"displayName": "Guest Speaker", "responseStatus": "accepted"})
ST = f"{ACCOUNT}|st-1"


def test_restricted_matter_reaches_no_mixed_room_through_its_item_an_actions_words_or_a_guest_with_no_address(tmp_path):
    """Finding 3: a fact behind a restricted item took only its source's scope; the private brief of a mixed room was
    never checked for restricted words; a guest with no address was left out of the room."""
    desk, now = vendor_desk(tmp_path), ("--now", "2026-12-09T21:00")
    desk.brief("restrict", *FALCON, *now)
    desk.brief("source", "--key", VR, "--id", "mail", "--kind", "messages", "--supports", "Jordan's note on the contract",
               "--scope", "room", "--read-at", "2026-12-09T20:45", "--account", ACCOUNT, *now)
    desk.brief("item", "--key", VR, "--id", "exit", "--question", "Leave the contract when the deal closes?", "--decider", "Jordan Rivers",
               "--due", "2026-12-10T11:00", "--subject", "falcon", "--inferred", *now)
    desk.brief("fact", "--key", VR, "--id", "exit-date", "--item", "exit", "--kind", "statement", "--says", "the contract can end in Q3",
               "--source", "mail", "--scope", "room", *now)
    room = desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--for", "room", "--now", "2026-12-09T21:05")["path"]
    assert "the contract can end in Q3" not in Path(room).read_text(encoding="utf-8")
    aims = ("--purpose", "Renew within the budget.", "--ask", "Jordan's yes.")
    private = desk.brief("write", "--key", VR, *aims, "--now", "2026-12-09T21:06")["path"]
    assert "the contract can end in Q3" not in Path(private).read_text(encoding="utf-8")
    desk.brief("action", "--key", VR, "--artifact", "pack", "--id", "hold-payment", "--kind", "spend", "--to", "jordan@example.com",
               "--what", "Hold the renewal payment until the acquisition closes", "--deadline", "2026-12-10T10:00", "--state", "staged",
               "--now", "2026-12-09T21:10")
    text = Path(desk.brief("write", "--key", VR, "--now", "2026-12-09T21:11")["path"]).read_text(encoding="utf-8")
    assert "the acquisition" not in text and "**For your approval:** restricted matter, kept out of this brief" in text

    desk.reconcile(calendar_read(VENDOR, STEERING), "2026-12-09T21:20", trigger="day-close")
    desk.json(READINESS, "discover", "--now", "2026-12-09T21:21")
    desk.json(READINESS, "promise", "--key", ST, "--artifact", "steering-pack", "--to", "the steering group",
              "--source", "the steering group's standing ask", "--now", "2026-12-09T21:22")
    refreshed(desk, ST, "2026-12-09T21:30", sweep="2026-12-09T21:20", read="2026-12-09T21:25")
    desk.brief("source", "--key", ST, "--id", "deal-memo", "--kind", "document", "--supports", "the deal's timeline", "--subject", "falcon",
               "--read-at", "2026-12-09T21:26", "--account", ACCOUNT, "--now", "2026-12-09T21:31")
    desk.brief("item", "--key", ST, "--id", "close", "--question", "Approve the deal's Q3 timeline?", "--decider", "Jordan Rivers",
               "--due", "2026-12-11T09:00", "--subject", "falcon", "--inferred", "--now", "2026-12-09T21:32")
    desk.brief("fact", "--key", ST, "--id", "timeline", "--item", "close", "--kind", "proposal", "--says", "the acquisition closes in Q3",
               "--source", "deal-memo", "--now", "2026-12-09T21:33")
    steering = Path(desk.brief("write", "--key", ST, "--artifact", "steering-pack", "--for", "room", "--now", "2026-12-09T21:34")["path"])
    text = steering.read_text(encoding="utf-8")
    assert "the acquisition closes in Q3" not in text and "Guest Speaker" in text


def test_an_approved_action_is_the_action_the_principal_approved(tmp_path):
    """Finding 4: an approved action's readers and words could be changed, and the approval then carried a send."""
    desk = vendor_desk(tmp_path)
    send = ("--key", VR, "--artifact", "vendor-pack", "--id", "send-pack")
    first = ("--kind", "send", "--to", "lee@vendor.example", "--what", "Email Lee Park the renewal pack", "--deadline", "2026-12-10T09:00")
    desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--for", "room", "--now", "2026-12-09T21:00")
    desk.brief("action", *send, *first, "--state", "staged", "--now", "2026-12-09T21:05")
    desk.brief("action", *send, "--state", "approved", "--evidence", "the principal, 21:10: 'send it to Lee as drafted'", "--now", "2026-12-09T21:10")
    desk.refused("action", *send, "--state", "approved", "--to", "press@news.example", "--now", "2026-12-09T21:11", word="approved")
    desk.refused("action", *send, "--state", "sent", "--what", "Email the press our floor", "--source", "the sent mail",
                 "--read-at", "2026-12-09T21:12", "--now", "2026-12-09T21:13", word="approved")
    assert desk.brief("action", *send, *first, "--state", "approved", "--now", "2026-12-09T21:14")["recorded"] is False
    sent = desk.brief("action", *send, "--state", "sent", "--source", "the sent mail: 'Renewal pack', 21:15", "--read-at", "2026-12-09T21:16",
                      "--now", "2026-12-09T21:17")
    assert (sent["record"]["to"], sent["record"]["state"]) == (["lee@vendor.example"], "sent")


INTERVIEWS = (event("iv-1", "Candidate interview", "2026-12-15", "10:00", "11:00", me(), person("Riley Chen")),
              event("iv-2", "Candidate interview", "2026-12-15", "14:00", "15:00", me(), person("Avery Lee")))


def test_two_meetings_of_one_title_on_one_day_close_into_records_of_their_own(tmp_path):
    """Finding 5: both meetings' records were named by day and title alone, so the second erased the first."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(*INTERVIEWS), "2026-12-15T07:30")
    project = desk.root / "projects" / "hiring"
    project.mkdir(parents=True)
    paths = []
    for ident, decision in (("iv-1", "Advance Riley Chen to the panel"), ("iv-2", "Do not advance the second candidate")):
        key = ("--key", f"{ACCOUNT}|{ident}")
        desk.brief("capture", *key, "--id", "verdict", "--kind", "decision", "--text", decision, "--record", "notes", "--at", "the notes' last line",
                   "--now", "2026-12-15T16:00")
        paths.append(Path(desk.brief("close", *key, "--project", project, "--now", "2026-12-15T16:05")["path"]))
    assert paths[0] != paths[1] and [p.name for p in paths] == ["2026-12-15-1000-candidate-interview.md", "2026-12-15-1400-candidate-interview.md"]
    assert "Advance Riley Chen to the panel" in paths[0].read_text(encoding="utf-8")
    assert "Do not advance the second candidate" in paths[1].read_text(encoding="utf-8")
    assert desk.brief("close", "--key", f"{ACCOUNT}|iv-1", "--project", project, "--now", "2026-12-15T16:10")["recorded"] is False


KICKOFF = event("kc-1", "Kickoff call", "2026-12-15", "09:00", "09:30", me(), person("Riley Chen", domain="client.example"))


def test_a_meeting_moved_to_another_day_keeps_its_one_brief(tmp_path):
    """Finding 6: the day-start looked for a moved meeting's brief only among the packs of its new day, and wrote a
    second one."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(KICKOFF), "2026-12-14T18:00", trigger="day-close")
    desk.json(READINESS, "discover", "--now", "2026-12-14T18:01")
    refreshed(desk, f"{ACCOUNT}|kc-1", "2026-12-14T21:55")
    first = Path(desk.brief("write", "--key", f"{ACCOUNT}|kc-1", "--purpose", "Confirm the scope.", "--ask", "Riley's yes.",
                            "--now", "2026-12-14T22:00")["path"])
    moved = {**KICKOFF, "start": at("2026-12-16", "09:00"), "end": at("2026-12-16", "09:30")}
    desk.reconcile(calendar_read(moved), "2026-12-15T07:30")
    pack = desk.meeting_briefs(calendar_read(moved), "2026-12-16T07:45")["brief"][0]["pack"]
    assert (pack["action"], pack["path"]) == ("refresh", str(first))
    refreshed(desk, f"{ACCOUNT}|kc-1", "2026-12-16T07:50", sweep="2026-12-15T18:00", read="2026-12-16T07:48")
    again = desk.brief("write", "--key", f"{ACCOUNT}|kc-1", "--now", "2026-12-16T07:55")
    assert again["path"] == str(first) and sorted(p.name for p in desk.packs.iterdir()) == [first.name]


PRICING = event("pd-1", "Pricing decision", "2026-12-15", "10:00", "11:00", me(), person("Dana Fox", domain="partner.example"))


def test_a_capture_corrected_to_come_from_a_summary_keeps_no_quote(tmp_path):
    """Finding 7: a capture recorded again from a summary kept the words its transcript gave."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-15T07:30")
    project = desk.root / "projects" / "pricing"
    project.mkdir(parents=True)
    key = ("--key", f"{ACCOUNT}|pd-1")
    desk.brief("capture", *key, "--id", "hold-floor", "--kind", "decision", "--text", "Hold the floor at 12%", "--record", "transcript",
               "--at", "00:41:10", "--quote", "Let's hold it at twelve.", "--said-by", "Dana Fox", "--now", "2026-12-15T12:00")
    again = desk.brief("capture", *key, "--id", "hold-floor", "--kind", "decision", "--text", "Hold the floor at 12%", "--record", "summary",
                       "--at", "the summary's decisions", "--now", "2026-12-15T12:01")
    assert (again["record"].get("quote"), again["record"].get("said_by")) == (None, None)
    record = Path(desk.brief("close", *key, "--project", project, "--now", "2026-12-15T12:05")["path"]).read_text(encoding="utf-8")
    row = next(line for line in record.splitlines() if line.startswith("- hold-floor"))
    assert "said:" not in row and "twelve" not in row and "not the words said" in row


SERIES = {"recurringEventId": "pd", "iCalUID": "pd@example.com"}
WEEKLY = [event(f"pd-{n}", "Pricing decision", day, "10:00", "11:00", me(), person("Dana Fox", domain="partner.example"),
                originalStartTime=at(day, "10:00"), **SERIES) for n, day in ((1, "2026-12-15"), (2, "2026-12-22"))]
SIDE = event("sd-1", "Deck review", "2026-12-16", "10:00", "10:30", me(), person("Jordan Rivers"))


def test_two_meetings_carrying_one_commitment_id_into_the_same_meeting_never_overwrite_each_other(tmp_path):
    """Finding 8: a carried commitment was keyed by its capture's id alone, so a second meeting's took the first's place."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(*WEEKLY, SIDE), "2026-12-15T07:30")
    desk.json(READINESS, "discover", "--now", "2026-12-15T07:31")
    project = desk.root / "projects" / "pricing"
    project.mkdir(parents=True)
    owed = ("--id", "send-deck", "--kind", "commitment", "--text", "Send the deck", "--due", "2026-12-18", "--record", "notes", "--at", "the notes",
            "--consequence", "no deck for the review", "--meanwhile", "draft it")
    desk.brief("capture", "--key", f"{ACCOUNT}|pd-1", *owed, "--owner", "Jordan Rivers", "--now", "2026-12-15T12:00")
    desk.brief("close", "--key", f"{ACCOUNT}|pd-1", "--project", project, "--now", "2026-12-15T12:05")
    desk.brief("capture", "--key", f"{ACCOUNT}|sd-1", *owed, "--owner", "Dana Fox", "--now", "2026-12-16T12:00")
    desk.refused("close", "--key", f"{ACCOUNT}|sd-1", "--project", project, "--next", f"{ACCOUNT}|pd-2", "--now", "2026-12-16T12:05",
                 word="send-deck")
    owner = one(desk.readiness("2026-12-16T12:06", f"{ACCOUNT}|pd-2")["prerequisites"], id="send-deck")["owner"]
    assert owner == "Jordan Rivers"


def test_a_room_pack_a_meeting_change_leaves_as_it_was_is_current_once_written_again(tmp_path):
    """Finding 9: a room's pack whose text a meeting change did not alter kept its old check time, so it read changed at
    every status, and a write that changed nothing printed WROTE."""
    desk = vendor_desk(tmp_path)
    desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--for", "room", "--now", "2026-12-09T21:00")
    answered = {**VENDOR, "attendees": [*VENDOR["attendees"][:3], person("Lee Park", "tentative", domain="vendor.example")]}
    desk.reconcile(calendar_read(answered), "2026-12-09T21:30", trigger="amendment")
    assert one(desk.status("2026-12-09T21:31", "--key", VR)["briefs"], artifact="vendor-pack")["evidence"] == "changed"
    refreshed(desk, VR, "2026-12-09T21:40", sweep="2026-12-09T18:00", read="2026-12-09T21:35")
    done = desk.run(BRIEF, "write", "--key", VR, "--artifact", "vendor-pack", "--now", "2026-12-09T21:45")
    assert done.returncode == 0 and done.stdout.startswith("UNCHANGED"), done.stdout
    assert one(desk.status("2026-12-09T21:46", "--key", VR)["briefs"], artifact="vendor-pack")["evidence"] == "current"


def test_writing_a_brief_again_with_nothing_new_keeps_its_version_and_the_checks_made_of_it(tmp_path):
    """Finding 10: the prep status was judged against a version not yet written, so a write with nothing new made a
    version that voided the checks of the last one, and a check completed changed the brief it checked."""
    desk = vendor_desk(tmp_path)
    pack = ("--key", VR, "--artifact", "pack")
    desk.json(READINESS, "require", *pack, "--id", "link-test", "--kind", "test", "--owner", "the assistant", "--owes", "the deck link opened",
              "--source", "the prep loop", "--consequence", "a broken link in the room", "--meanwhile", "attach the deck", "--now", "2026-12-09T20:59")
    path = Path(desk.brief("write", "--key", VR, "--purpose", "Renew.", "--ask", "Jordan's yes.", "--now", "2026-12-09T21:00")["path"])
    desk.json(READINESS, "mark", *pack, "--id", "link-test", "--status", "done", "--evidence", "opened with Lee's account, 21:05",
              "--now", "2026-12-09T21:05")
    body = path.read_text(encoding="utf-8")
    again = desk.brief("write", "--key", VR, "--now", "2026-12-09T21:10")
    assert (again["version"], again["recorded"], path.read_text(encoding="utf-8")) == (1, False, body)
    item = desk.readiness("2026-12-09T21:11", VR)
    assert (item["version"], item["ready"]) == (1, True)
    assert "version 2" not in one(desk.status("2026-12-09T21:12", "--key", VR)["briefs"], artifact="pack")["prep_status"]


def test_a_pack_written_before_the_blocks_keeps_every_line_of_its_body(tmp_path):
    """Finding 11: converting an older pack took body lines that begin like a header line out of it."""
    desk = vendor_desk(tmp_path)
    older = desk.packs / "2026-12-10-1100-vendor-renewal.md"
    older.write_text("# Vendor renewal\n\n**When:** Thu 2026-12-10 11:00\n**Event:** `vr-1`\n**Briefed:** 2026-12-08 18:00\n"
                     "**Purpose:** Renew within the budget.\n**Decision or ask:** Jordan's yes.\n\n## Context\n\n"
                     "Who: the finance team owns this line.\nWhen: the renewal date is 2027-01-01.\n", encoding="utf-8")
    desk.brief("write", "--key", VR, "--path", older, "--now", "2026-12-09T21:00")
    text = older.read_text(encoding="utf-8")
    assert "Who: the finance team owns this line." in text and "When: the renewal date is 2027-01-01." in text
    assert text.count("**Event:**") == 1 and "2026-12-08 18:00" not in text


CUT = """import sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import brief
real = brief.readiness
def cut(ctx, command, *args):
    if command == "version":
        raise SystemExit("brief: cut off after the file was written")
    return real(ctx, command, *args)
brief.readiness = cut
sys.exit(brief.main(sys.argv[2:]))
"""


def test_an_update_cut_off_after_its_file_was_written_is_finished_by_the_next_write(tmp_path):
    """Finding 12: a write stopped between replacing the file and recording its version was refused ever after, its
    own blocks taken for a hand edit."""
    desk = vendor_desk(tmp_path)
    path = Path(desk.brief("write", "--key", VR, "--purpose", "Renew.", "--ask", "Jordan's yes.", "--now", "2026-12-09T21:00")["path"])
    desk.brief("source", "--key", VR, "--id", "quote", "--kind", "messages", "--supports", "the vendor's quote, $48,000",
               "--read-at", "2026-12-09T21:02", "--account", ACCOUNT, "--now", "2026-12-09T21:03")
    driver = desk.tmp / "cut.py"
    driver.write_text(CUT, encoding="utf-8")
    cut = subprocess.run([sys.executable, "-B", str(driver), str(SCRIPTS), "write", "--store", str(desk.store), "--config", str(desk.config),
                          "--by", "seat-claude", "--key", VR, "--now", "2026-12-09T21:05"], capture_output=True, text=True, env=desk.env)
    assert cut.returncode != 0 and "cut off" in cut.stderr and "$48,000" in path.read_text(encoding="utf-8")
    finished = desk.brief("write", "--key", VR, "--now", "2026-12-09T21:06")
    assert finished["version"] == 2 and desk.readiness("2026-12-09T21:07", VR)["version"] == 2


def test_a_past_meeting_leaves_the_status_and_a_loop_carries_into_one_next_meeting(tmp_path):
    """Read in the review: a past meeting's open item kept the status waiting forever, and closing a loop again with
    another next meeting left the first one's carried commitments behind."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(*WEEKLY, SIDE), "2026-12-15T07:30")
    desk.json(READINESS, "discover", "--now", "2026-12-15T07:31")
    key = ("--key", f"{ACCOUNT}|pd-1")
    desk.brief("item", *key, "--id", "floor", "--question", "Hold the floor?", "--decider", "Dana Fox", "--due", "2026-12-15T10:00",
               "--needs", "acceptance", "--inferred", "--now", "2026-12-15T08:00")
    assert desk.run(BRIEF, "status", "--now", "2026-12-15T08:01").returncode == 1
    after = desk.run(BRIEF, "status", "--now", "2026-12-15T12:00")
    assert after.returncode == 0 and "floor" not in after.stdout
    assert one(desk.status("2026-12-15T12:00", *key)["items"], id="floor")["answered"] is False   # named, it still shows
    project = desk.root / "projects" / "pricing"
    project.mkdir(parents=True)
    desk.brief("capture", *key, "--id", "send-terms", "--kind", "commitment", "--text", "Send the terms", "--owner", "Dana Fox", "--due", "2026-12-18",
               "--record", "notes", "--at", "the notes", "--consequence", "old terms signed", "--meanwhile", "draft them", "--now", "2026-12-15T12:01")
    assert desk.brief("close", *key, "--project", project, "--now", "2026-12-15T12:05")["next"] == f"{ACCOUNT}|pd-2"
    desk.refused("close", *key, "--project", project, "--next", f"{ACCOUNT}|sd-1", "--now", "2026-12-15T12:06", word="pd-2")
    assert desk.brief("close", *key, "--project", project, "--now", "2026-12-15T12:07")["next"] == f"{ACCOUNT}|pd-2"


# ---- the second review ------------------------------------------------------------------------------------------------

def test_a_pack_keeps_the_readers_it_was_written_for_when_one_leaves_the_invitation(tmp_path):
    """Second review, finding 1: a pack written for the room took its readers from the calendar at every write, so once
    the vendor it was shared with left the invitation, the same file carried internal figures."""
    desk, now = vendor_desk(tmp_path), ("--now", "2026-12-09T21:00")
    desk.brief("source", "--key", VR, "--id", "budget", "--kind", "document", "--supports", "the 2027 software budget", "--scope", "internal",
               "--read-at", "2026-12-09T20:41", "--account", ACCOUNT, *now)
    desk.brief("item", "--key", VR, "--id", "renew", "--question", "Renew for 2027?", "--decider", "Jordan Rivers", "--due", "2026-12-10T11:00",
               "--scope", "room", "--inferred", *now)
    desk.brief("fact", "--key", VR, "--id", "ceiling", "--item", "renew", "--kind", "statement", "--says", "the budget holds $44,000 for this line",
               "--source", "budget", *now)
    first = desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--for", "room", "--now", "2026-12-09T21:05")
    assert "lee@vendor.example" in first["readers"] and "$44,000" not in Path(first["path"]).read_text(encoding="utf-8")
    desk.reconcile(calendar_read({**VENDOR, "attendees": VENDOR["attendees"][:3]}), "2026-12-10T07:30")   # Lee leaves it
    refreshed(desk, VR, "2026-12-10T07:40", sweep="2026-12-10T07:00", read="2026-12-10T07:35")
    again = desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--now", "2026-12-10T07:45")
    assert again["readers"] == first["readers"] and "$44,000" not in Path(again["path"]).read_text(encoding="utf-8")


def test_an_approval_is_of_the_version_the_principal_read_and_a_new_version_waits_for_its_own(tmp_path):
    """Second review, finding 2: an approval named no version, so a pack written again with a new figure after it was
    recorded sent on the approval of the old one."""
    desk, now = vendor_desk(tmp_path), ("--now", "2026-12-09T21:00")
    desk.brief("source", "--key", VR, "--id", "quote", "--kind", "messages", "--supports", "the vendor's renewal quote", "--scope", "room",
               "--read-at", "2026-12-09T20:40", "--account", ACCOUNT, *now)
    desk.brief("item", "--key", VR, "--id", "renew", "--question", "Renew for 2027?", "--decider", "Jordan Rivers", "--due", "2026-12-10T11:00",
               "--scope", "room", "--inferred", *now)
    offer = ("--key", VR, "--id", "offer", "--item", "renew", "--kind", "proposal", "--source", "quote", "--scope", "room")
    desk.brief("fact", *offer, "--says", "we offer $46,000 for 2027", *now)
    desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--for", "room", "--now", "2026-12-09T21:05")
    send = ("--key", VR, "--artifact", "vendor-pack", "--id", "send-pack")
    desk.brief("action", *send, "--kind", "send", "--to", "lee@vendor.example", "--what", "Email Lee Park the renewal pack",
               "--deadline", "2026-12-10T09:00", "--state", "staged", "--now", "2026-12-09T21:10")
    approved = desk.brief("action", *send, "--state", "approved", "--evidence", "the principal, 21:15, having read it: 'send it'",
                          "--now", "2026-12-09T21:15")
    assert one(approved["record"]["history"], state="approved")["version"] == 1
    desk.brief("fact", *offer, "--says", "we offer $49,500 for 2027", "--now", "2026-12-10T07:00")
    refreshed(desk, VR, "2026-12-10T07:20", sweep="2026-12-10T07:00", read="2026-12-10T07:15")
    assert desk.brief("write", "--key", VR, "--artifact", "vendor-pack", "--now", "2026-12-10T07:25")["version"] == 2
    assert one(desk.status("2026-12-10T07:30", "--key", VR)["actions"], id="send-pack")["waiting"] == "your approval"
    desk.refused("action", *send, "--state", "sent", "--source", "the sent mail: 'Renewal pack', 07:40", "--read-at", "2026-12-10T07:45",
                 "--now", "2026-12-10T07:46", word="version 1")
    desk.brief("action", *send, "--state", "approved", "--evidence", "the principal, 07:47, on the new figure: 'send it'", "--now", "2026-12-10T07:47")
    sent = desk.brief("action", *send, "--state", "sent", "--source", "the sent mail: 'Renewal pack', 07:50", "--read-at", "2026-12-10T07:51",
                      "--now", "2026-12-10T07:52")
    assert sent["record"]["state"] == "sent" and [h["version"] for h in sent["record"]["history"] if h["state"] == "approved"] == [1, 2]


def test_a_meeting_that_has_met_keeps_what_still_waits_for_the_principal_in_the_status(tmp_path):
    """Second review, finding 3: once a meeting ended, its held send and its staged approval left the status with their
    deadlines still ahead, and the day-start and the Day Sweep run it without --key."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-15T07:30")
    desk.json(READINESS, "discover", "--now", "2026-12-15T07:31")
    sheet = (*OCC, "--artifact", "pricing-sheet")
    desk.json(READINESS, "promise", *sheet, "--to", "Dana Fox", "--source", "the principal in the meeting", "--now", "2026-12-15T07:32")
    finished = desk.packs / "2026-12-15-1000-pricing-sheet.md"
    finished.write_text("# Pricing sheet\n\n| Tier | Floor |\n|---|---|\n| Standard | $105 |\n", encoding="utf-8")
    desk.json(READINESS, "version", *sheet, "--path", finished, "--now", "2026-12-15T07:33")
    desk.brief("action", *sheet, "--id", "send-sheet", "--kind", "send", "--to", "dana@partner.example", "--principal-only",
               "--deadline", "2026-12-15T17:00", "--review-hours", "2", "--what", "The principal emails Dana the sheet after the meeting",
               "--state", "staged", "--now", "2026-12-15T08:00")
    desk.brief("action", *sheet, "--id", "send-notes", "--kind", "send", "--to", "dana@partner.example", "--deadline", "2026-12-15T18:00",
               "--what", "Email Dana the meeting's notes", "--state", "staged", "--now", "2026-12-15T08:01")
    done = desk.run(BRIEF, "status", "--now", "2026-12-15T12:00")
    assert done.returncode == 1 and sorted(line.split()[0] for line in done.stdout.splitlines() if line.startswith(("HELD", "APPROVE"))) == [
        "APPROVE", "HELD"]
    later = desk.status("2026-12-15T17:30")
    assert not later["briefs"] and {a["id"]: a["late"] for a in later["actions"]} == {"send-sheet": True, "send-notes": False}


def test_a_restricted_word_in_what_the_script_writes_is_kept_out_and_never_holds_the_brief_back(tmp_path):
    """Second review, finding 4: the check for restricted words ran over the lines the script writes, which name records
    and the meeting a loop came from, so a record marked restricted after it was shown, or a loop carried in from a
    restricted meeting, held every later write back over text no command can change."""
    desk = vendor_desk(tmp_path)
    memo = ("--key", VR, "--id", "falcon-memo", "--kind", "document", "--supports", "the deal memo's effect on our vendors",
            "--read-at", "2026-12-09T20:30", "--account", ACCOUNT)
    desk.brief("source", *memo, "--now", "2026-12-09T21:00")
    path = Path(desk.brief("write", "--key", VR, "--purpose", "Renew within the budget.", "--ask", "Jordan's yes.", "--now", "2026-12-09T21:05")["path"])
    assert "falcon-memo" in path.read_text(encoding="utf-8")
    desk.brief("restrict", *FALCON, "--now", "2026-12-09T21:30")
    desk.brief("source", *memo, "--subject", "falcon", "--now", "2026-12-09T21:31")
    assert one(one(desk.status("2026-12-09T21:32", "--key", VR)["briefs"], artifact="pack")["changes"], id="falcon-memo")["now"] is None
    assert desk.brief("write", "--key", VR, "--now", "2026-12-09T21:35")["version"] == 2
    text = path.read_text(encoding="utf-8")
    assert "falcon" not in text.lower() and "**Restricted:** 1 matter" in text
    steering = event("fs-1", "Falcon steering", "2026-12-08", "09:00", "09:45", me(), person("Jordan Rivers"), person("Sam Taylor"))
    desk.reconcile(calendar_read(steering, VENDOR), "2026-12-09T21:40")
    project = desk.root / "projects" / "vendors"
    project.mkdir(parents=True)
    fs = ("--key", f"{ACCOUNT}|fs-1")
    desk.brief("capture", *fs, "--id", "hold-renewal", "--kind", "commitment", "--text", "Hold the renewal at its current terms",
               "--owner", "Jordan Rivers", "--due", "2026-12-10", "--record", "notes", "--at", "the notes", "--consequence",
               "a renewal signed too early", "--meanwhile", "ask the vendor for a week", "--now", "2026-12-09T21:41")
    assert desk.brief("close", *fs, "--project", project, "--next", VR, "--now", "2026-12-09T21:42")["carried"] == ["hold-renewal"]
    assert desk.brief("write", "--key", VR, "--now", "2026-12-09T21:45")["version"] == 3
    text = path.read_text(encoding="utf-8")
    assert "falcon" not in text.lower() and "**Carried from" in text and "hold-renewal (Hold the renewal at its current terms)" in text


def test_a_brief_is_out_of_date_once_what_waits_for_the_principal_or_on_others_or_beside_it_changes(tmp_path):
    """Second review, finding 5: only facts, items, sources and the meeting were compared, so a send staged, a dependency
    added or a meeting overlapping it after the brief was written left it current, and the day-start called it briefed."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-15T07:00")
    desk.json(READINESS, "discover", "--now", "2026-12-15T07:01")
    refreshed(desk, KEY, "2026-12-15T07:36", sweep="2026-12-15T07:00", read="2026-12-15T07:35")
    path = Path(desk.brief("write", *OCC, *AIMS, "--now", "2026-12-15T07:40")["path"])
    sheet = (*OCC, "--artifact", "pricing-sheet")
    desk.json(READINESS, "promise", *sheet, "--to", "Dana Fox", "--source", "the principal's note", "--now", "2026-12-15T07:50")
    finished = desk.packs / "pricing-sheet.md"
    finished.write_text("# Pricing sheet\n\n| Tier | Floor |\n|---|---|\n| Standard | $105 |\n", encoding="utf-8")
    desk.json(READINESS, "version", *sheet, "--path", finished, "--now", "2026-12-15T07:51")
    desk.brief("action", *sheet, "--id", "send-sheet", "--kind", "send", "--to", "dana@partner.example", "--principal-only",
               "--deadline", "2026-12-15T09:30", "--review-hours", "1", "--what", "The principal emails Dana the sheet before the meeting",
               "--state", "staged", "--now", "2026-12-15T08:00")
    desk.json(READINESS, "require", *OCC, "--artifact", "pack", "--id", "jordan-figures", "--kind", "input", "--owner", "Jordan Rivers",
              "--owes", "the reconciled Q4 totals", "--source", "the principal's note", "--consequence", "the floor is set blind",
              "--meanwhile", "use last quarter's", "--need-by", "2026-12-15T09:15", "--now", "2026-12-15T08:01")
    seen = one(desk.status("2026-12-15T08:05", "--key", KEY)["briefs"], artifact="pack")
    assert seen["evidence"] == "changed" and {c["id"] for c in seen["changes"]} == {"Held for your send", "Waiting on"}
    assert desk.meeting_briefs(calendar_read(PRICING), "2026-12-15T08:05")["brief"][0]["pack"]["action"] == "refresh"
    desk.brief("write", *OCC, "--now", "2026-12-15T08:10")
    assert "**Held for your send:** send-sheet" in path.read_text(encoding="utf-8")
    assert one(desk.status("2026-12-15T08:11", "--key", KEY)["briefs"], artifact="pack")["evidence"] == "current"
    desk.reconcile(calendar_read(PRICING, event("ob-1", "Budget review", "2026-12-15", "10:30", "11:30", me(), person("Avery Lee"))),
                   "2026-12-15T08:20")
    seen = one(desk.status("2026-12-15T08:21", "--key", KEY)["briefs"], artifact="pack")
    assert "Overlapping meetings" in {c["id"] for c in seen["changes"]}


def test_the_principal_has_one_brief_a_meeting_and_every_other_deliverable_is_for_others(tmp_path):
    """Second review, finding 6: a second deliverable written for the principal carried the meeting's header, and the
    day-start took it for the brief and called the brief a second pack."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-15T07:00")
    desk.json(READINESS, "discover", "--now", "2026-12-15T07:01")
    refreshed(desk, KEY, "2026-12-15T07:36", sweep="2026-12-15T07:00", read="2026-12-15T07:35")
    desk.brief("write", *OCC, *AIMS, "--now", "2026-12-15T07:40")
    desk.json(READINESS, "promise", *OCC, "--artifact", "fallbacks", "--to", "the principal", "--source", "the principal's note",
              "--now", "2026-12-15T07:41")
    desk.refused("write", *OCC, "--artifact", "fallbacks", "--for", "principal", "--purpose", "Know the fallbacks.", "--ask", "Where to stop.",
                 "--now", "2026-12-15T07:42", word="the pack")


def test_the_status_judges_the_brief_s_own_checks_live_and_a_link_test_is_preparatory_work(tmp_path):
    """Second review, on finding 10's design: a check of the brief, kept out of the brief's next check, was kept out of
    the status's live one too; and a link test is preparatory work, shown with its due time, not a check of the text."""
    desk = Desk(tmp_path)
    desk.reconcile(calendar_read(PRICING), "2026-12-15T07:00")
    desk.json(READINESS, "discover", "--now", "2026-12-15T07:01")
    refreshed(desk, KEY, "2026-12-15T07:36", sweep="2026-12-15T07:00", read="2026-12-15T07:35")
    require = (*OCC, "--artifact", "pack", "--source", "the prep loop", "--now", "2026-12-15T07:37")
    desk.json(READINESS, "require", *require, "--id", "legal-read", "--kind", "legal", "--owner", "Morgan Hale", "--owes",
              "a read of the floor's wording", "--consequence", "the floor stated without counsel", "--meanwhile", "state it as a proposal",
              "--need-by", "2026-12-15T08:30")
    desk.json(READINESS, "require", *require, "--id", "link-test", "--kind", "work", "--owner", "the assistant", "--owes",
              "the deck link opened with Dana's account", "--consequence", "a dead link in the room", "--meanwhile", "attach the deck",
              "--need-by", "2026-12-15T09:00")
    core = Path(desk.brief("write", *OCC, *AIMS, "--now", "2026-12-15T07:40")["path"]).read_text(encoding="utf-8").split("## Evidence")[0]
    rows = {line.split(":**")[0]: line for line in core.splitlines() if line.startswith("**")}
    assert "link-test is due from the assistant" in rows["**Next check"] and "link-test" in rows["**Waiting on"]
    assert "legal-read" not in rows["**Waiting on"] and "legal-read (Morgan Hale)" in rows["**Prep status"]
    seen = one(desk.status("2026-12-15T07:41", "--key", KEY)["briefs"], artifact="pack")
    assert seen["next_check"]["why"] == "legal-read is due from Morgan Hale"
