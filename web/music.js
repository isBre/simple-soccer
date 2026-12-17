// The menu music of the Game area: songs synthesised with Web Audio (no audio files) by a small step sequencer,
// played on web/sound.js's "music" bus. They play on every Game page except the match itself (the crowd takes over there) and
// never in the Lab: web/game.js calls play(mood) / stop() as the routes change, web/lab/app.js stop() when the Lab opens.
// Two moods: "menu" (most pages) and "hype" (S.mood: faster, louder songs while your match is one click away: the quick match, Ranked,
// the puzzle, and the Climb / tournament / career hubs when your match waits). A change of mood crossfades; songs never cross moods.
// A song is data (SONGS): tempo, key, scale, one chord per bar, 16-step patterns for the drums, bass, keys and arpeggio, a
// melody in scale degrees and a form (sections that switch the parts on and off). After its form a song hands over to another.
//   melody tokens (one per 16th): 1..7 a scale degree (' an octave up, , an octave down), - hold the note, . rest
//   bass tokens (bass.vol: its level, 1 = default; bass.grit: a wider, rougher sound): R root, O root an octave up, 5 fifth, 3 the chord's third, 7 its seventh, - hold, . rest
//   arpeggio tokens: 0..4 the chord's notes from the bottom, . rest;  keys and brass tokens: x play the chord, - hold, . rest
//   drum tokens: x hit, X accent, o soft, . rest;  form parts: k kick, s snare, c clap, h hat, o open hat, b bass, p keys,
//   a arpeggio, l lead, z brass chords, r a build: a rising sweep and a snare roll over the entry's bars (its last bar
//   without the kick); the next entry lands with a boom
// The longer songs name their sections (verse, chorus, bridge ...): a form entry [bars, parts, section, lift] plays that
// section's own chords (from its first bar) and melody, and its own drums / bass / keys / arp patterns where it has them, lifted
// by `lift` semitones (a key change for the last chorus); a section's own `lead` ({ inst, oct }) changes who plays its melody. A form entry without a section uses the song's chords and melody.
"use strict";

const Music = (() => {
  const MAJOR = [0, 2, 4, 5, 7, 9, 11], MINOR = [0, 2, 3, 5, 7, 8, 10], DORIAN = [0, 2, 3, 5, 7, 9, 10];
  const SONGS = [
    { name: "Kickoff", bpm: 120, key: 60, scale: MAJOR, swing: 0, pump: true,
      chords: ["C", "G", "Am", "F"],
      drums: { k: "x...x...x...x...", c: "....x.......x...", h: "o.o.o.o.o.o.o.o.", o: "..x...x...x...x." },
      bass: { pat: "..R...R...R.R.O.", cut: 900 },
      keys: { inst: "pad" }, arp: { pat: "0.2.1.3.0.2.1.3.", inst: "pluck" },
      lead: { inst: "lead", oct: 12, mel: [
        "5 - - 3 - - 1 - 2 - 3 - 5 - - -", "5 - - 2 - - 7, - 2 - 4 - 2 - - -", "3 - - 1 - - 6, - 1 - 3 - 6 - - -", "6 - 5 - 4 - 3 - 1 - - - . . . .",
        "5 - - 3 - - 1' - - - 7 - 5 - - -", "7 - - 5 - - 2' - - - 1' - 7 - 5 -", "6 - - - 1' - 6 - 5 - 3 - 5 - - -", "4 - - - 3 - - - 2 - - - 1 - - -"] },
      form: [[4, "hopa"], [8, "kchobpl"], [4, "hopab"], [8, "kchobpal"], [4, "khp"]] },
    { name: "Golden Hour", bpm: 84, key: 65, scale: MAJOR, swing: 0.2, crackle: true,
      chords: ["Bbmaj7", "Am7", "Gm7", "C7"],
      drums: { k: "x.....x...x.....", s: "....x.......x...", h: "x.o.x.o.x.o.x.oo" },
      bass: { pat: "R-----..R---5-..", cut: 520, vol: 0.5 },
      keys: { inst: "ep", pat: "x-------..x-----" },
      lead: { inst: "ep", oct: 0, mel: [
        "3' - - - - - 1' - 6 - - - 4 - - -", "5 - - - 3 - - - 2 - 3 - - - - -", "4 - - - 2 - - - 1 - - - 6, - - -", "7, - - - 2 - - - 5 - 4 - 3 - 2 -",
        "6 - 1' - 3' - - - 2' - 1' - 6 - - -", "5 - - - - - 3 - 5 - 7 - - - - -", "6 - - - 4 - - - 2 - 4 - 6 - - -", "5 - - - - - - - . . . . . . . ."] },
      form: [[4, "hpb"], [8, "kshbpl"], [4, "khpb"], [8, "kshbpl"], [4, "hp"]] },
    { name: "Terrace", bpm: 126, key: 57, scale: MINOR, swing: 0, pump: true,
      chords: ["Am", "F", "C", "G"],
      drums: { k: "x...x...x...x...", c: "....x.......x...", h: "xoxoxoxoxoxoxoxo" },
      bass: { pat: "R.R.O.R.R.R.O.R.", cut: 1300 },
      keys: { inst: "pad" }, arp: { pat: "0.1.2.1.0.1.2.1.", inst: "pluck" },
      lead: { inst: "lead", oct: 12, mel: [
        "5 - - - 5 - 3 - 5 - 6 - 5 - 3 -", "1' - - - 6 - - - 5 - - - 3 - - -", "5 - - - 5 - 3 - 5 - 7 - 1' - 7 -", "7 - - - 5 - - - 4 - - - 2 - - -",
        "1' - - - 7 - 5 - 1' - - - 7 - 5 -", "6 - - - 5 - 3 - 1 - - - 3 - - -", "3 - 5 - 7 - 5 - 3 - 5 - 7 - 1' -", "2' - - - 1' - - - 7 - - - 5 - - -"] },
      form: [[4, "khap"], [8, "kchbpl"], [4, "hpa"], [8, "kchbpal"], [4, "kchbp"]] },
    { name: "Sunday League", bpm: 104, key: 62, scale: DORIAN, swing: 0.12,
      chords: ["Dm7", "G7", "Dm7", "G7"],
      drums: { k: "x..x..x...x..x..", s: "....x..o....x...", h: "xoxoxoxoxoxoxoxo" },
      bass: { pat: "R..R..O.R.R...7.", cut: 1100 },
      keys: { inst: "stab", pat: "..x...x...x..x.." },
      lead: { inst: "lead", oct: 12, mel: [
        ". . 5 - 7 - 5 - 3 - 1 - . . 3 4", "6 - - - 4 - 6 - 1' - - - 6 - - -", ". . 5 - 7 - 1' - 7 - 5 - 3 - 5 -", "4 - - - - - 3 - 1 - - - . . . .",
        "1' - . 1' 7 - 5 - 7 - . 7 5 - 3 -", "4 - 6 - 1' - 6 - 4 - - - 3 - 1 -", "5 - - 5 7 - 5 - 3 - 5 - 7 - 1' -", "6 - - - - - - - 4 - - - . . . ."] },
      form: [[4, "khbs"], [8, "kshbpl"], [4, "khbp"], [8, "kshbpl"], [4, "kshb"]] },
    // ---- the longer songs: verse, chorus, bridge (about two minutes each) ----
    { name: "Extra Time", bpm: 128, key: 52, scale: MINOR, swing: 0, pump: true,
      drums: { k: "x...x...x...x...", c: "....x.......x...", h: "xoxoxoxoxoxoxoxo", o: "..x...x...x...x." },
      bass: { pat: "R..R..R.O..R..5.", cut: 1200 },
      keys: { inst: "pad" }, arp: { pat: "0.1.2.3.2.1.0.2.", inst: "pluck" },
      lead: { inst: "lead", oct: 12 },
      sections: {
        verse: { chords: ["Em", "C", "G", "D"], mel: [
          "5 - - - 3 - 1 - 3 - 5 - . . 3 4", "6 - - - 5 - 3 - 1 - - - . . 1 2", "3 - - - 2 - 3 - 5 - - - 7 - 5 -", "4 - - - 2 - - - 7, - - - . . . .",
          "5 - - - 3 - 1 - 3 - 5 - . . 1' 7", "6 - - - 5 - 6 - 1' - - - 6 - 5 -", "3 - - - 5 - - - 7 - 5 - 3 - 2 -", "2 - - - - - - - . . . . . . . ."] },
        pre: { chords: ["Am", "C", "Dsus4", "D"], bass: "R.R.R.R.R.R.R.R.", mel: [
          "1 - 3 - 4 - 3 - 4 - 6 - 4 - 3 -", "3 - 5 - 6 - 5 - 6 - 1' - 6 - 5 -", "7 - 4 - 7 - 1' - 7 - - - 4 - - -", "2' - - - - - - - . . . . 7 - 1' -"] },
        chorus: { chords: ["C", "G", "D", "Em"], mel: [
          "3' - - - 2' - 1' - 2' - 3' - - - 1' -", "7 - - - 5 - - - 3 - 5 - 7 - - -", "4 - - - 2' - - - 1' - 7 - 4 - - -", "5 - - - - - - - 3 - 5 - 7 - 1' -",
          "3' - - - 2' - 1' - 2' - 3' - - - 4' -", "5' - - - 4' - 3' - 2' - - - 1' - 7 -", "7 - - - 2' - - - 4' - - - 2' - 1' -", "1' - - - - - - - . . . . . . . ."] },
        bridge: { chords: ["Am", "Em", "C", "D"], arp: "0...2...1...3...", mel: [
          "1' - - - - - 7 - 6 - - - 4 - - -", "5 - - - - - - - 3 - - - 1 - - -", "6 - - - 5 - 6 - 1' - - - 3' - - -", "2' - - - - - - - 1' - 7 - 6 - 4 -"] },
        outro: { chords: ["Em", "C", "G", "D"] },
      },
      form: [[4, "hpa", "outro"], [8, "kchbpl", "verse"], [4, "kchbpal", "pre"], [8, "kchobpal", "chorus"], [8, "kchbpal", "verse"],
        [4, "kchbpal", "pre"], [8, "kchobpal", "chorus"], [8, "hpal", "bridge"], [4, "kchbpa", "pre"], [8, "kchobpal", "chorus", 2],
        [4, "khpa", "outro", 2]] },
    { name: "Floodlights", bpm: 90, key: 67, scale: MAJOR, swing: 0.18,
      drums: { k: "x......x..x.....", s: "....x.......x...", h: "x.x.x.x.x.x.x.xo" },
      bass: { pat: "R-----.5R---..3.", cut: 560, vol: 0.55 },
      keys: { inst: "ep", pat: "x-------..x-----" },
      lead: { inst: "ep", oct: 0 },
      sections: {
        verse: { chords: ["Cmaj7", "Bm7", "Em7", "Em7", "Am7", "Bm7", "Cmaj7", "D7"], mel: [
          "3 - - - 5 - - - 6 - - - 5 - 3 -", "2 - - - - - 3 - 5 - - - . . . .", "6, - - - 7, - 1 - 2 - - - 3 - - -", "5 - - - 3 - - - . . . . 1 - 2 -",
          "3 - - - 1 - - - 6, - - - 1 - 3 -", "5 - - - 3 - - - 2 - - - 3 - 5 -", "1' - - - 6 - 5 - 3 - - - 5 - - -", "4 - - - 3 - 2 - - - . . . . . ."] },
        chorus: { chords: ["Gmaj7", "Em7", "Am7", "D7"], keys: "x---..x---x-..x-", mel: [
          "5 - - - 1' - - - 7 - 1' - 2' - - -", "3' - - - - - 2' - 1' - - - 7 - 5 -", "6 - - - 1' - - - 3' - - - 2' - 1' -", "2' - - - - - - - 1' - 7 - 6 - - -",
          "5 - - - 1' - - - 7 - 1' - 2' - 3' -", "3' - - - 5' - - - 3' - 2' - 1' - - -", "6 - - - 1' - - - 3' - 2' - 1' - 6 -", "1' - - - 7 - - - . . . . . . . ."] },
        bridge: { chords: ["Em7", "A7", "Cmaj7", "Bm7", "Em7", "A7", "Am7", "D7"], bass: "R-------5-------", mel: [
          "1' - - - - - - - 7 - 5 - 3 - - -", "2 - - - - - - - 3 - 5 - 6 - - -", "5 - - - 3 - - - 1 - - - 3 - 5 -", "6 - - - - - 5 - 2 - - - . . . .",
          "1' - - - - - 2' - 3' - - - 2' - 1' -", "6 - - - - - - - 5 - 6 - 3 - - -", "1' - - - 6 - - - 3 - - - 5 - - -", "2' - - - 1' - - - 7 - - - 6 - - -"] },
      },
      form: [[4, "hp", "chorus"], [8, "kshbpl", "verse"], [8, "kshbpl", "chorus"], [8, "khbpl", "verse"], [8, "kshbpl", "chorus"],
        [8, "hbpl", "bridge"], [8, "kshbpl", "chorus"], [4, "hp", "chorus"]] },
    { name: "Wing Play", bpm: 112, key: 64, scale: DORIAN, swing: 0.1,
      drums: { k: "x..x..x...x..x..", s: "....x..o....x...", h: "xoxoxoxoxoxoxoxo", o: "......x.......x." },
      bass: { pat: "R..O..R.R..5..O.", cut: 1150 },
      keys: { inst: "stab", pat: "..x...x...x..x.." },
      lead: { inst: "lead", oct: 12 },
      sections: {
        verse: { chords: ["Em7", "A7"], mel: [
          "1 - 3 - . 1 . 3 5 - - - 3 - 1 -", "6 - - - 5 - 6 - 1' - - - 6 - 5 -", "1 - 3 - . 1 . 3 5 - 7 - 1' - 7 -", "6 - - - - - 5 - 4 - - - . . . .",
          "5 - . 5 7 - 5 - 3 - . 3 1 - 3 -", "4 - 3 - 4 - 6 - 1' - - - 2' - 1' -", "7 - - - 5 - - - 3 - 5 - 7 - 5 -", "6 - - - - - - - . . . . 2 - 3 -"] },
        chorus: { chords: ["Gmaj7", "A7", "F#m7", "Bm7"], keys: "x.x...x.x.x..x..", mel: [
          "7 - - - 5 - 7 - 2' - - - 1' - 7 -", "1' - - - 6 - - - 5 - 6 - - - . .", "4 - - - 6 - - - 1' - - - 2' - 1' -", "7 - - - - - - - 5 - - - 4 - 5 -",
          "7 - - - 5 - 7 - 2' - - - 3' - 2' -", "1' - - - 3' - - - 1' - 6 - 5 - - -", "6 - - - 4 - 6 - 1' - 2' - 1' - 6 -", "5 - - - - - - - . . . . . . . ."] },
        bridge: { chords: ["F#m7", "Bm7", "Gmaj7", "A7"], bass: "R-..R-....R-..5.", keys: "x-------........", mel: [
          "2' - - - - - - - 1' - - - 6 - - -", "7 - - - - - - - 5 - - - 4 - - -", "3 - - - 5 - - - 7 - - - 2' - - -", "1' - - - - - - - . . . . . . . ."] },
      },
      form: [[4, "khbs", "verse"], [8, "kshbpl", "verse"], [8, "kshobpl", "chorus"], [8, "kshbpl", "verse"], [8, "kshobpl", "chorus"],
        [8, "hbpl", "bridge"], [8, "kshobpl", "chorus"], [4, "kshb", "verse"]] },
    { name: "Top Corner", bpm: 124, key: 62, scale: MAJOR, swing: 0, pump: true,
      drums: { k: "x...x...x...x...", c: "....x.......x...", h: "x.x.x.x.x.x.x.x.", o: "..x...x...x...x." },
      bass: { pat: "R.O.R.O.R.O.5.O.", cut: 1000 },
      keys: { inst: "pad" }, arp: { pat: "0.1.2.0.1.2.0.1.", inst: "pluck" },
      lead: { inst: "lead", oct: 12 },
      sections: {
        verse: { chords: ["D", "A", "Bm", "G"], mel: [
          "3 - - - 1 - 3 - 5 - - - 3 - 2 -", "2 - - - 7, - 2 - 5 - - - . . . .", "3 - - - 1 - 3 - 6 - - - 5 - 3 -", "4 - - - - - 3 - 2 - - - . . . .",
          "3 - - - 1 - 3 - 5 - - - 1' - 7 -", "7 - - - 5 - - - 2' - - - 1' - 7 -", "6 - - - 5 - 6 - 1' - - - 6 - 5 -", "4 - - - - - - - 5 - - - 6 - 7 -"] },
        pre: { chords: ["Em7", "G", "Asus4", "A"], bass: "R.R.R.R.R.R.R.R.", mel: [
          "2 - - - 4 - - - 6 - - - 5 - 4 -", "4 - - - 6 - - - 1' - - - 7 - 6 -", "1' - - - - - 7 - 1' - - - 2' - - -", "7 - - - - - - - . . . . 5 - 7 -"] },
        chorus: { chords: ["Bm", "G", "D", "A"], mel: [
          "1' - - - 1' - 7 - 1' - - - 3' - - -", "2' - - - 1' - 7 - 6 - - - 5 - - -", "5 - - - 1' - - - 3' - - - 2' - 1' -", "7 - - - - - 5 - 7 - - - 1' - 2' -",
          "3' - - - - - 2' - 1' - - - 6 - 1' -", "2' - - - 1' - 2' - 3' - - - 2' - 1' -", "1' - - - 5 - - - 3 - 5 - 1' - - -", "7 - - - - - - - . . . . . . . ."] },
        bridge: { chords: ["G", "A", "F#m", "Bm", "G", "A", "Bm", "A"], arp: "0..1..2..1..0...", mel: [
          "6 - - - - - - - 5 - - - 4 - - -", "5 - - - - - - - 3 - - - 2 - - -", "3 - - - - - - - 7, - - - 3 - - -", "3 - - - - - - - 1 - - - 6, - - -",
          "6 - - - - - - - 1' - - - 7 - 6 -", "5 - - - - - - - 7 - - - 2' - - -", "3' - - - - - - - 2' - - - 1' - - -", "7 - - - - - - - 5 - - - 7 - - -"] },
      },
      form: [[4, "hpa", "chorus"], [8, "kchbpl", "verse"], [4, "kchbpal", "pre"], [8, "kchobpal", "chorus"], [8, "kchbpal", "verse"],
        [4, "kchbpal", "pre"], [8, "kchobpal", "chorus"], [8, "hpal", "bridge"], [8, "kchobpal", "chorus"], [4, "khpa", "chorus"]] },
    { name: "Away Day", bpm: 96, key: 60, scale: MINOR, swing: 0.08,
      drums: { k: "x.........x.....", s: "........x.......", h: "x.x.x.x.x.x.x.x." },
      bass: { pat: "R-----R-..R-5-..", cut: 700, vol: 0.6 },
      keys: { inst: "ep", pat: "x-----..x-----.." }, arp: { pat: "0...1...2...1...", inst: "pluck" },
      lead: { inst: "lead", oct: 0 },
      sections: {
        verse: { chords: ["Cm7", "Fm7", "Abmaj7", "G7"], mel: [
          "5 - - - - - 3 - 5 - 7 - 1' - - -", "1' - - - 6 - - - 4 - - - 3 - 4 -", "3 - - - 5 - - - 1 - - - 3 - 5 -", "2 - - - - - - - 5, - - - . . . .",
          "5 - - - - - 3 - 5 - 7 - 2' - 1' -", "1' - - - 6 - - - 1' - - - 3' - - -", "3' - - - 1' - - - 5 - - - 6 - 5 -", "4 - - - - - - - 2 - - - 5, - - -"] },
        chorus: { chords: ["Abmaj7", "Bb", "Gm7", "Cm7"], drums: { k: "x.....x...x.....", s: "....x.......x...", h: "xoxoxoxoxoxoxoxo" },
          bass: "R-----R-R---7---", arp: "0.1.2.3.2.1.0.1.", mel: [
          "1' - - - 1' - 2' - 3' - - - 2' - 1' -", "2' - - - - - 1' - 7 - - - 5 - - -", "7 - - - 5 - - - 4 - 5 - 7 - - -", "1' - - - - - - - . . 5 - 7 - 1' -",
          "3' - - - 2' - 1' - 3' - - - 5' - - -", "4' - - - - - 3' - 2' - - - 1' - - -", "7 - - - 2' - - - 1' - 7 - 5 - - -", "1' - - - - - - - . . . . . . . ."] },
        bridge: { chords: ["Fm7", "Gm7", "Abmaj7", "Bb", "Fm7", "Gm7", "Abmaj7", "G7"], mel: [
          "6 - - - - - - - 4 - - - 1 - - -", "7 - - - - - - - 5 - - - 2 - - -", "1' - - - - - - - 5 - - - 3 - - -", "2' - - - - - - - 1' - 7 - 4 - - -",
          "6 - - - 1' - - - 3' - - - 1' - - -", "7 - - - 2' - - - 4' - - - 2' - - -", "3' - - - - - 1' - 5 - - - 1' - - -", "2' - - - - - - - 5 - - - 4 - 2 -"] },
      },
      form: [[4, "hpa", "verse"], [8, "kshbpl", "verse"], [8, "kshbpal", "chorus"], [8, "kshbpal", "verse"], [8, "kshbpal", "chorus"],
        [8, "hbpal", "bridge"], [8, "kshbpal", "chorus"], [4, "hpa", "chorus"]] },
    { name: "Through Ball", bpm: 122, key: 57, scale: MAJOR, swing: 0, pump: true,
      drums: { k: "x...x...x...x...", c: "....x.......x...", h: "x.xox.xox.xox.xo", o: "..x...x...x...x." },
      bass: { pat: "R..R..O.R..R..5.", cut: 1000 },
      keys: { inst: "pad" }, arp: { pat: "0.2.1.2.3.2.1.2.", inst: "pluck" },
      lead: { inst: "lead", oct: 12 },
      sections: {
        verse: { chords: ["A", "E", "F#m", "D"], mel: [
          "1 - 3 - 5 - - 3 . 5 - - 3 - 1 -", "2 - - - 7, - 2 - 5 - - - . . . .", "1 - 3 - 6 - - 5 . 6 - - 5 - 3 -", "4 - - - 6 - 4 - 1 - - - . . . .",
          "1 - 3 - 5 - - 3 . 5 - - 1' - 5 -", "7 - - - 5 - 7 - 2' - - - 7 - 5 -", "6 - - 5 . 6 - - 1' - - - 6 - 5 -", "4 - - - 6 - - - 1' - - - . . . ."] },
        chorus: { chords: ["D", "E", "C#m", "F#m"], mel: [
          "6 - 6 - . 6 - 1' - - - 6 - 5 - -", "5 - - 7 - - 2' - - - 1' - 7 - 5 -", "5 - 5 - . 5 - 7 - - - 5 - 3 - -", "3 - - 6 - - 1' - - - . . 1' - 2' -",
          "3' - - 2' . 1' - - 6 - - - 1' - 2' -", "2' - - 1' . 7 - - 5 - - - 7 - 1' -", "7 - - - 5 - - - 3 - 5 - 7 - - -", "1' - - - - - - - . . . . . . . ."] },
        bridge: { chords: ["Bm", "C#m", "D", "E"], arp: "0...1...2...1...", mel: [
          "4 - - - - - 6 - 2' - - - 6 - - -", "5 - - - - - 7 - 3' - - - 7 - - -", "6 - - - - - 1' - 4' - - - 3' - 1' -", "2' - - - - - - - 5 - 6 - 7 - 2' -"] },
      },
      form: [[4, "hpa", "chorus"], [8, "kchbpl", "verse"], [8, "kchobpal", "chorus"], [8, "kchbpal", "verse"], [8, "kchobpal", "chorus"],
        [8, "hbpal", "bridge"], [8, "kchobpal", "chorus", 2], [4, "khpa", "chorus", 2]] },
    { name: "Sunday Morning", bpm: 86, key: 63, scale: MAJOR, swing: 0.2, crackle: true,
      drums: { k: "x.....x...x.....", s: "....x.......x...", h: "x.o.x.oox.o.x.o." },
      bass: { pat: "R-----5.R---..3.", cut: 520, vol: 0.5 },
      keys: { inst: "ep", pat: "x-----..x-------" },
      lead: { inst: "ep", oct: 0 },
      sections: {
        verse: { chords: ["Ebmaj7", "Cm7", "Fm7", "Bb7"], mel: [
          "3 - - - 5 - - - 7 - - - 5 - 3 -", "6 - - - - - 5 - 3 - - - . . . .", "4 - - - 6 - - - 1' - - - 6 - 4 -", "5 - - - - - 4 - 2 - - - . . . .",
          "3 - - - 5 - - - 7 - - - 1' - 7 -", "3' - - - - - 1' - 6 - - - 5 - - -", "6 - - - 4 - - - 2 - 4 - 6 - 1' -", "7 - - - - - - - . . . . . . . ."] },
        chorus: { chords: ["Abmaj7", "Bb7", "Gm7", "Cm7"], keys: "x---..x---x-..x-", mel: [
          "1' - - - - - 6 - 1' - - - 3' - - -", "2' - - - - - 1' - 7 - - - 5 - - -", "7 - - - - - 5 - 7 - - - 2' - - -", "1' - - - - - - - 6 - - - 5 - - -",
          "1' - - - - - 6 - 1' - 3' - 5' - - -", "4' - - - 2' - - - 7 - - - 2' - - -", "2' - - - 7 - - - 5 - - - 7 - - -", "1' - - - - - - - . . . . . . . ."] },
        bridge: { chords: ["Fm7", "Gm7", "Abmaj7", "Bb7"], bass: "R-------5-------", keys: "x---------------", mel: [
          "6 - - - - - - - 4 - - - 6 - - -", "7 - - - - - - - 5 - - - 7 - - -", "1' - - - - - - - 6 - - - 1' - - -", "2' - - - - - - - 7 - - - 5 - - -"] },
      },
      form: [[4, "hp", "verse"], [8, "kshbpl", "verse"], [8, "kshbpl", "chorus"], [8, "khbpl", "verse"], [8, "kshbpl", "chorus"],
        [4, "hbpl", "bridge"], [8, "kshbpl", "chorus"], [4, "hp", "chorus"]] },
    { name: "Nutmeg", bpm: 108, key: 57, scale: DORIAN, swing: 0.14,
      drums: { k: "x..x....x.x..x..", s: "....x..o....x..o", h: "xoxoxoxoxoxoxoxo", o: "..............x." },
      bass: { pat: "R..R.7O...R.5.7.", cut: 1150 },
      keys: { inst: "stab", pat: "...x..x....x..x." },
      lead: { inst: "lead", oct: 12 },
      sections: {
        verse: { chords: ["Am7", "D7"], mel: [
          "1 - . 1 3 - 4 - 5 - . 3 . 1 - -", "6 - . 6 5 - 4 - 3 - . 4 . 1 - -", "1 - . 1 3 - 4 - 5 - . 7 . 1' - -", "6 - - - 4 - - - . . . . . . 3 4",
          "5 - . 5 7 - 5 - 1' - . 7 . 5 - -", "6 - . 4 6 - 1' - 3' - . 1' . 6 - -", "5 - 7 - 5 - 3 - 1 - 3 - 5 - 3 -", "4 - - - - - - - . . . . . . . ."] },
        chorus: { chords: ["Cmaj7", "G", "D7", "Am7"], keys: "x..x..x.x..x..x.", mel: [
          "5 - - 5 . 7 - - 2' - - - 7 - 5 -", "4 - - 4 . 7 - - 2' - - - 4' - 2' -", "1' - - 1' . 6 - - 3' - - - 1' - 6 -", "5 - - - 7 - - - 1' - - - . . . .",
          "5 - - 5 . 7 - - 2' - - - 3' - 2' -", "2' - - 7 . 4 - - 7 - - - 2' - - -", "3' - - 1' . 6 - - 4 - 6 - 1' - 7 -", "1' - - - - - - - . . . . . . . ."] },
        bridge: { chords: ["Bm7", "Em7", "Cmaj7", "D7"], bass: "R-..R-....R-..5.", keys: "x-......x-......", mel: [
          "6 - - - - - 4 - 2 - - - 4 - - -", "5 - - - - - 7 - 2' - - - . . . .", "3' - - - - - 2' - 7 - - - 5 - - -", "6 - - - - - - - 4 - - - 6 - 1' -"] },
      },
      form: [[4, "khbs", "verse"], [8, "kshbpl", "verse"], [8, "kshobpl", "chorus"], [8, "kshbpl", "verse"], [8, "kshobpl", "chorus"],
        [8, "hbpl", "bridge"], [8, "kshobpl", "chorus"], [4, "kshb", "verse"]] },
    { name: "Night Bus Home", bpm: 94, key: 62, scale: MINOR, swing: 0.1,
      drums: { k: "x.......x.x.....", s: "....x.......x...", h: "x.o.x.o.x.o.x.oo" },
      bass: { pat: "R---..R-5---..7-", cut: 650, vol: 0.6 },
      keys: { inst: "ep", pat: "x-------x---..x-" }, arp: { pat: "0..1..2..3..2...", inst: "pluck" },
      lead: { inst: "lead", oct: 0 },
      sections: {
        verse: { chords: ["Dm7", "Bbmaj7", "Fmaj7", "C"], mel: [
          "1 - - - 3 - - - 5 - - - 3 - 5 -", "6 - - - - - 5 - 3 - - - . . . .", "5 - - - 3 - - - 7 - - - 5 - 3 -", "4 - - - - - - - 2 - - - . . . .",
          "1 - - - 3 - - - 5 - - - 7 - 1' -", "1' - - - - - 6 - 5 - - - 3 - - -", "7 - - - 5 - - - 2' - - - 1' - 7 -", "7 - - - - - - - 4 - - - . . . ."] },
        chorus: { chords: ["Gm7", "C", "Am7", "Dm7"], drums: { k: "x.....x.x.......", h: "xoxoxoxoxoxoxoxo" }, arp: "0.1.2.3.2.1.2.1.", mel: [
          "1' - - - 6 - 1' - 3' - - - 1' - - -", "2' - - - - - 1' - 7 - - - 4 - - -", "7 - - - 5 - 7 - 2' - - - 7 - - -", "1' - - - - - - - 5 - - - 7 - - -",
          "1' - - - 3' - - - 4' - - - 3' - 1' -", "2' - - - - - 3' - 4' - - - 2' - - -", "2' - - - 7 - - - 5 - - - 7 - - -", "1' - - - - - - - . . . . . . . ."] },
        bridge: { chords: ["Bbmaj7", "Am7", "Gm7", "A7"], bass: "R-------5-------", mel: [
          "5 - - - - - - - 6 - - - 1' - - -", "5 - - - - - - - 4 - - - 2 - - -", "4 - - - - - - - 6 - - - 1' - - -", "2' - - - - - - - 5 - - - 4 - 2 -"] },
      },
      form: [[4, "hpa", "verse"], [8, "kshbpl", "verse"], [8, "kshbpal", "chorus"], [8, "kshbpal", "verse"], [8, "kshbpal", "chorus"],
        [4, "hbpal", "bridge"], [8, "kshbpal", "chorus"], [4, "hpa", "verse"]] },
    { name: "Golden Goal", bpm: 126, key: 54, scale: MINOR, swing: 0, pump: true,
      drums: { k: "x...x...x...x...", c: "....x.......x...", h: "xoxoxoxoxoxoxoxo", o: "..x...x...x...x." },
      bass: { pat: "R.RR..R.O.R...5.", cut: 1200 },
      keys: { inst: "pad" }, arp: { pat: "0.1.2.3.4.3.2.1.", inst: "pluck" },
      lead: { inst: "lead", oct: 12 },
      sections: {
        verse: { chords: ["F#m", "A", "E", "D"], mel: [
          "1 - 1 - 3 - 5 - - - 3 - 1 - - -", "3 - 3 - 5 - 7 - - - 5 - 3 - - -", "4 - - - 2 - 4 - 7 - - - 4 - 2 -", "3 - - - - - - - 1 - - - . . . .",
          "1 - 1 - 3 - 5 - - - 7 - 1' - - -", "7 - 5 - 3 - 5 - - - 7 - 3' - - -", "2' - - - 7 - 4 - 7 - - - 2' - - -", "1' - - - - - - - 6 - - - . . . ."] },
        pre: { chords: ["Bm", "D", "Esus4", "E"], bass: "R.R.R.R.R.R.R.R.", mel: [
          "4 - - - 6 - - - 1' - - - 6 - 4 -", "6 - - - 1' - - - 3' - - - 1' - 6 -", "4 - - - 7 - - - 3' - - - 4' - - -", "2' - - - - - - - . . 7 - 1' - 2' -"] },
        chorus: { chords: ["D", "E", "F#m", "A", "D", "E", "F#m", "F#m"], mel: [
          "3' - - 3' - - 1' - 6 - 1' - 3' - - -", "2' - - 2' - - 7 - 4 - 7 - 2' - - -", "1' - - 1' - - 5 - 3 - 5 - 1' - - -", "7 - - - 2' - - - 3' - - - . . 2' -",
          "3' - - 3' - - 4' - 5' - - - 3' - 1' -", "4' - - 4' - - 2' - 7 - - - 2' - 3' -", "5' - - - 3' - - - 1' - - - 3' - 2' -", "1' - - - - - - - . . . . . . . ."] },
        bridge: { chords: ["Bm", "F#m", "D", "E"], arp: "0...2...1...3...", mel: [
          "1' - - - - - - - 6 - - - 4 - - -", "5 - - - - - - - 3 - - - 5 - - -", "6 - - - - - - - 1' - - - 3' - - -", "2' - - - - - - - 4' - - - 3' - 2' -"] },
      },
      form: [[4, "hpa", "verse"], [8, "kchbpl", "verse"], [4, "kchbpal", "pre"], [8, "kchobpal", "chorus"], [8, "kchbpal", "verse"],
        [4, "kchbpal", "pre"], [8, "kchobpal", "chorus"], [4, "hpal", "bridge"], [4, "kchbpa", "pre"], [8, "kchobpal", "chorus", 2], [4, "khpa", "verse", 2]] },
    // ---- before a match (mood "hype"): a short build (r), then the drop ----
    { name: "Tunnel Walk", mood: "hype", bpm: 140, key: 52, scale: MINOR, swing: 0, pump: true,
      drums: { k: "x...x...x...x.x.", c: "....x.......x...", h: "xoxoxoxoxoxoxoxo", o: "..x...x...x...x." },
      bass: { pat: "R.RR.RR.R.RR.RO.", cut: 1500, grit: true },
      keys: { inst: "pad" }, brass: "x.....x...x.....", arp: { pat: "0.1.2.1.3.1.2.1.", inst: "pluck" },
      lead: { inst: "lead", oct: 12 },
      sections: {
        build: { chords: ["Am", "C", "D", "D"], mel: [
          "4 - - - - - - - 6 - - - 1' - - -", "6 - - - - - - - 1' - - - 3' - - -", "2' - - - - - - - 4' - - - - - - -", "4' - - - - - - - . . . . . . . ."] },
        riff: { chords: ["Em", "Em", "C", "D"], lead: { inst: "brass", oct: 0 }, mel: [
          "1 - . 1 . . 1 - 3 - . 1 . . 7, -", "1 - . 1 . . 1 - 4 - 3 - 1 - - -", "1 - . 1 . . 1 - 3 - . 1 . . 3 -", "4 - . 4 . . 2 - 7, - - - 2 - - -",
          "5 - . 5 . . 5 - 7 - . 5 . . 3 -", "5 - . 5 . . 7 - 1' - 7 - 5 - - -", "6 - . 6 . . 5 - 3 - . 5 . . 6 -", "7 - - - 4 - - - 2 - 4 - 7 - - -"] },
        chorus: { chords: ["C", "D", "Em", "G", "C", "D", "Em", "Em"], mel: [
          "3' - - - 1' - - - 6 - - - 1' - 3' -", "4' - - - 2' - - - 7 - - - 2' - - -", "5' - - - 3' - - - 1' - 3' - 5' - - -", "5' - - - 3' - 2' - 7 - - - 3' - - -",
          "3' - - - 1' - - - 6 - 1' - 3' - - -", "4' - - - 3' - 2' - 4' - - - 2' - - -", "1' - - 1' - - 1' - 3' - - - 2' - 1' -", "1' - - - - - - - . . . . . . . ."] },
      },
      form: [[4, "rkhpa", "build"], [8, "kchobzl", "riff"], [8, "kchobpal", "chorus"], [8, "kchobzal", "riff"], [8, "kchobpzal", "chorus"],
        [4, "rkpal", "build"], [8, "kchobpzal", "chorus", 2], [4, "kchobz", "riff", 2]] },
    { name: "Stamp Your Feet", mood: "hype", vol: 1, bpm: 100, key: 57, scale: MINOR, swing: 0,
      drums: { k: "X.X...x.X.X.....", c: "....X.......X..o", h: "x.x.x.x.x.x.x.x.", o: "..............x." },
      bass: { pat: "R-R-....R-R-..5-", cut: 900, grit: true },
      keys: { inst: "pad" }, brass: "......x.......x.", arp: { pat: "0.1.2.1.0.1.2.1.", inst: "pluck" },
      lead: { inst: "choir", oct: 0 },
      sections: {
        verse: { chords: ["Am", "F", "C", "G", "Am", "F", "C", "Em"], mel: [
          "1 - - - 1 - 3 - 5 - - - - - . .", "6 - - - 5 - 3 - 1 - - - - - . .", "3 - - - 3 - 5 - 7 - - - - - . .", "7 - - - 4 - 2 - 4 - - - - - . .",
          "1' - - - 1' - 7 - 5 - - - - - . .", "6 - - - 5 - 6 - 1' - - - - - . .", "7 - - - 5 - 3 - 5 - - - 3 - - -", "2 - - - - - - - . . . . . . . ."] },
        chorus: { chords: ["F", "G", "Am", "C", "F", "G", "Am", "Am"], drums: { h: "xoxoxoxoxoxoxoxo" }, mel: [
          "1' - 1' - - - 1' - 3' - - - 1' - - -", "2' - 2' - - - 2' - 4' - - - 2' - - -", "3' - 3' - - - 1' - 5 - - - 1' - - -", "7 - - - 5 - - - 7 - - - 3' - - -",
          "1' - 1' - - - 1' - 3' - - - 4' - 3' -", "2' - 2' - - - 2' - 4' - - - 2' - - -", "1' - - - - - 7 - 1' - - - 3' - - -", "1' - - - - - - - - - - - . . . ."] },
        build: { chords: ["Dm", "Em", "F", "G"], mel: [
          "4 - - - - - - - 6 - - - - - - -", "5 - - - - - - - 7 - - - - - - -", "6 - - - - - - - 1' - - - - - - -", "7 - - - - - - - 2' - - - 2' - - -"] },
      },
      form: [[2, "rkc", "verse"], [8, "kcbzl", "verse"], [8, "kchobpzl", "chorus"], [8, "kchbzal", "verse"], [8, "kchobpzal", "chorus"],
        [4, "rkpl", "build"], [8, "kchobpzal", "chorus", 2], [2, "kcb", "verse", 2]] },
    { name: "Ninety Plus Four", mood: "hype", bpm: 150, key: 50, scale: MINOR, swing: 0, pump: true,
      drums: { k: "x...x...x...x...", c: "....x.......x...", h: "xoxoxoxoxoxoxoxo", o: "..x...x...x...x." },
      bass: { pat: "R.RRR.RRR.RRO.O.", cut: 1400, grit: true },
      keys: { inst: "pad" }, brass: "x..x..x.........", arp: { pat: "0121012301210123", inst: "pluck" },
      lead: { inst: "lead", oct: 12 },
      sections: {
        build: { chords: ["Gm", "Am", "Bb", "C"], arp: "0.1.2.3.0.1.2.3.", mel: [
          "4 - - - - - - - 1' - - - - - - -", "5 - - - - - - - 2' - - - - - - -", "6 - - - - - - - 3' - - - - - - -", "7 - - - - - - - 4' - - - 4' - - -"] },
        riff: { chords: ["Dm", "Bb", "F", "C", "Dm", "Bb", "Gm", "Am"], mel: [
          "1' . 7 . 5 . 7 . 1' . 3' - 1' . 7 .", "1' . 6 . 5 . 6 . 1' . 3' - 1' . 6 .", "7 . 5 . 3 . 5 . 7 . 2' - 7 . 5 .", "7 . 4 . 2 . 4 . 7 - - - 2' - - -",
          "1' . 7 . 5 . 7 . 1' . 3' - 5' - 3' -", "3' . 1' . 6 . 1' . 3' . 5' - 3' . 1' .", "4' . 3' . 1' . 3' . 4' . 6' - 4' . 3' .", "2' - - - 5' - - - 2' - - - 7 - - -"] },
        chorus: { chords: ["Bb", "C", "Dm", "F", "Bb", "C", "Dm", "Dm"], mel: [
          "3' - - - - - 1' - 3' - - - 5' - - -", "4' - - - - - 2' - 4' - - - 2' - - -", "5' - - - - - 3' - 1' - - - 3' - - -", "5' - - - 3' - - - 7 - - - 3' - - -",
          "3' - - - - - 1' - 6 - 1' - 3' - 5' -", "4' - - - - - 3' - 2' - - - 4' - - -", "5' - - 3' - - 1' - 5 - - - 1' - 2' -", "1' - - - - - - - . . . . . . . ."] },
      },
      form: [[4, "rkhpa", "build"], [8, "kchobzl", "riff"], [8, "kchobpal", "chorus"], [8, "kchobpzl", "riff"], [8, "kchobpzal", "chorus"],
        [4, "rkpal", "build"], [8, "kchobpzal", "chorus", 2], [4, "kchobza", "riff", 2]] },
    { name: "Full House", mood: "hype", bpm: 128, key: 60, scale: MAJOR, swing: 0, pump: true,
      drums: { k: "x...x...x...x...", c: "....x.......x..o", h: "xoxoxoxoxoxoxoxo", o: "..x...x...x...x." },
      bass: { pat: "R.R.R.O.R.R.R.5.", cut: 1300, grit: true },
      keys: { inst: "pad" }, brass: "x..x..x...x.....", arp: { pat: "0.2.1.3.2.0.3.1.", inst: "pluck" },
      lead: { inst: "choir", oct: 0 },
      sections: {
        build: { chords: ["Dm", "Em", "F", "G"], mel: [
          "2' - - - 1' - - - 6 - - - 4 - - -", "3' - - - 2' - - - 7 - - - 5 - - -", "4' - - - 3' - - - 1' - - - 6 - - -", "5' - - - - - - - 2' - - - 5' - - -"] },
        verse: { chords: ["C", "Am", "F", "G"], lead: { inst: "lead", oct: 12 }, mel: [
          "5 - - 5 - - 3 - 5 - - - 1' - 7 -", "6 - - 6 - - 5 - 3 - - - 1 - - -", "4 - - 4 - - 6 - 1' - - - 6 - 4 -", "5 - - - 2 - - - 5 - - - . . . .",
          "5 - - 5 - - 1' - 3' - - - 2' - 1' -", "1' - - 1' - - 6 - 3 - - - 6 - - -", "6 - - 6 - - 1' - 4' - - - 3' - 1' -", "2' - - - - - - - 5 - 6 - 7 - - -"] },
        chorus: { chords: ["F", "G", "Am", "C", "F", "G", "C", "C"], mel: [
          "1' - - - 1' - - - 1' - 2' - 3' - - -", "2' - - - 2' - - - 2' - 1' - 7 - - -", "1' - - - 1' - - - 3' - - - 1' - 6 -", "5 - - - - - - - 3 - 5 - 1' - - -",
          "1' - - - 1' - - - 4' - - - 3' - 1' -", "2' - - - 2' - - - 5' - - - 4' - 2' -", "3' - - - 2' - - - 1' - - - 3' - - -", "1' - - - - - - - - - - - . . . ."] },
      },
      form: [[4, "rkhpa", "build"], [8, "kchobpzal", "chorus"], [8, "kchbpl", "verse"], [4, "rkhpal", "build"], [8, "kchobpzal", "chorus"],
        [8, "kchbpal", "verse"], [4, "rkpal", "build"], [8, "kchobpzal", "chorus", 2], [4, "kchobpz", "chorus", 2]] },
    { name: "Derby Day", mood: "hype", bpm: 136, key: 55, scale: DORIAN, swing: 0.06, pump: true,
      drums: { k: "x..x..x.x..x..x.", s: "....x.......x..o", h: "x.xxx.xxx.xxx.xx", o: "......x.......x." },
      bass: { pat: "R.R..R.OR.R..R7.", cut: 1600, grit: true },
      keys: { inst: "pad" }, brass: "x.....x..x......", arp: { pat: "0.1.2.3.2.1.0.2.", inst: "pluck" },
      lead: { inst: "lead", oct: 12 },
      sections: {
        build: { chords: ["Bb", "C", "Dm", "F"], mel: [
          "3 - - - 5 - - - 7 - - - 3' - - -", "4 - - - 6 - - - 1' - - - 4' - - -", "5 - - - 7 - - - 2' - - - 5' - - -", "4' - - - - - - - 2' - - - 4' - - -"] },
        riff: { chords: ["Gm", "C", "Gm", "C", "Gm", "C", "Bb", "F"], lead: { inst: "brass", oct: 0 }, mel: [
          "1 . 1 3 . 1 . 4 - 3 . 1 . 7, - .", "1 . 1 3 . 1 . 6 - 4 . 3 . 1 - .", "1 . 1 3 . 1 . 4 - 5 . 7 . 5 - .", "6 - - 4 . 6 . 1' - - - . . . . .",
          "5 . 5 7 . 5 . 1' - 7 . 5 . 3 - .", "6 . 6 1' . 6 . 4 - 3 . 4 . 6 - .", "7 . 7 5 . 3 . 5 - 7 . 2' . 7 - .", "4 - - 7 . 2' . 4' - - - . . . . ."] },
        chorus: { chords: ["Bb", "F", "Gm", "C", "Bb", "F", "Gm", "Gm"], drums: { k: "x...x...x...x..." }, mel: [
          "5 - - 7 - - 3' - - - 2' - 7 - - -", "4 - - 7 - - 2' - - - 1' - 7 - - -", "5 - - 1' - - 3' - - - 2' - 1' - - -", "6 - - - 1' - - - 4' - - - 3' - 1' -",
          "5' - - 3' - - 7 - - - 3' - 5' - - -", "4' - - 2' - - 7 - - - 2' - 4' - - -", "3' - - - 2' - - - 1' - - - 5 - 7 -", "1' - - - - - - - . . . . . . . ."] },
      },
      form: [[2, "rksh", "riff"], [8, "kshobl", "riff"], [8, "kshobpal", "chorus"], [8, "kshobzl", "riff"], [8, "kshobpzal", "chorus"],
        [4, "rkpal", "build"], [8, "kshobpzal", "chorus", 2], [4, "kshobz", "riff", 2]] },
  ];
  const NOTE = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
  const QUAL = { "": [0, 4, 7], m: [0, 3, 7], "7": [0, 4, 7, 10], maj7: [0, 4, 7, 11], m7: [0, 3, 7, 10], sus4: [0, 5, 7], add9: [0, 4, 7, 14] };
  function chord(name) {
    const m = /^([A-G])([#b]?)(.*)$/.exec(name);
    return { root: (NOTE[m[1]] + (m[2] === "#" ? 1 : m[2] === "b" ? -1 : 0) + 12) % 12, iv: QUAL[m[3]] || QUAL[""] };
  }
  const win = (n, lo) => lo + (((n - lo) % 12) + 12) % 12;                 // the note n moved into [lo, lo + 12)
  const hz = (m) => 440 * Math.pow(2, (m - 69) / 12);
  const tokens = (s) => s.trim().split(/\s+/);
  // a melody bar to notes: [[step, midi, steps held], ...]
  function melody(bar, S, oct) {
    const tk = tokens(bar), out = [];
    tk.forEach((x, i) => {
      const m = /^([1-7])(['’,]*)$/.exec(x);
      if (!m) return;
      let n = 1; while (tk[i + n] === "-") n++;
      const deg = Number(m[1]) - 1, sh = [...m[2]].reduce((a, c) => a + (c === "," ? -12 : 12), 0);
      out.push([i, S.key + oct + S.scale[deg] + sh, n]);
    });
    return out;
  }
  for (const S of SONGS) {                                                   // parse once (and say so if a bar is malformed)
    const mel = (b, oct) => { if (tokens(b).length !== 16) console.warn("music: a melody bar of", S.name, "is not 16 steps:", b); return melody(b, S, oct); };
    S.mood = S.mood || "menu"; S.vol = S.vol || (S.mood === "hype" ? 1.25 : 1);             // the pump-up songs a little louder
    S.ch = (S.chords || []).map(chord);
    S.mel = (S.lead.mel || []).map((b) => mel(b, S.lead.oct));
    S.secs = {};
    for (const [k, X] of Object.entries(S.sections || {})) {
      const lead = { ...S.lead, ...X.lead };
      S.secs[k] = { ...X, lead, ch: X.chords.map(chord), mel: X.mel ? X.mel.map((b) => mel(b, lead.oct)) : S.mel, D: { ...S.drums, ...X.drums } };
    }
    for (const f of S.form) if (f[2] && !S.secs[f[2]]) console.warn("music:", S.name, "has no section", f[2]);
    S.bars = S.form.reduce((a, f) => a + f[0], 0);
  }

  let ac = null, out = null, timer = 0, cur = null, want = false, mood = "menu", startT = 0, last = -1, hidden = false;
  const LOOK = 0.2, TICK = 40, TO_HYPE = 400, TO_MENU = 4000;                 // ms before a new mood's song takes over (a short look at another page keeps the song)

  // ---------- one song playing ----------
  function begin(i, at) {
    const S = SONGS[i], g = ac.createGain(), pump = ac.createGain(), dl = ac.createDelay(1), fb = ac.createGain(), dlf = ac.createBiquadFilter(), dlo = ac.createGain();
    g.gain.setValueAtTime(0.0001, at); g.gain.exponentialRampToValueAtTime(S.vol, at + (S.mood === "hype" ? 0.3 : 1.2)); g.connect(out);
    pump.connect(g);
    const beat = 60 / S.bpm;
    dl.delayTime.value = beat * 0.75; fb.gain.value = 0.32; dlf.type = "lowpass"; dlf.frequency.value = 2400; dlo.gain.value = 0.5;
    dl.connect(dlf); dlf.connect(fb); fb.connect(dl); dlf.connect(dlo); dlo.connect(g);
    Sound.send(g, 0.18);
    last = i;
    return { i, S, g, pump, dl, step: 0, next: at, st: beat / 4 };
  }
  function end(c, fade = 1) {
    if (!c) return;
    const t = ac.currentTime;
    c.g.gain.cancelScheduledValues(t); c.g.gain.setValueAtTime(Math.max(c.g.gain.value, 0.0001), t); c.g.gain.exponentialRampToValueAtTime(0.0001, t + fade);
    setTimeout(() => { try { c.g.disconnect(); } catch (e) {} }, (fade + 3) * 1000);
  }
  function section(S, bar) {                                                 // [the section's parts, bar inside it, its length, name, lift]
    let b = bar % S.bars;
    for (const [n, parts, sec, lift] of S.form) { if (b < n) return [parts, b, n, sec, lift || 0]; b -= n; }
    return [S.form[0][1], 0, S.form[0][0], S.form[0][2], S.form[0][3] || 0];
  }
  function tick() {
    if (!cur || !ac) return;
    while (cur.next < ac.currentTime + LOOK) {
      const c = cur, bar = Math.floor(c.step / 16);
      if (bar >= c.S.bars) {                                                 // the song is over: the next one, after a breath
        end(c, 0.5);
        cur = begin(pick(), c.next + c.st * 4);
        continue;
      }
      play(c, c.step % 16, bar, c.next + (c.step % 2 ? c.S.swing * c.st : 0));
      c.step++; c.next += c.st;
    }
  }
  const bags = {};                                                          // mood -> its songs still to come, shuffled: each one plays before any repeats
  function pick() {
    let b = bags[mood];
    if (!b || !b.length) {
      b = bags[mood] = SONGS.map((S, i) => i).filter((i) => SONGS[i].mood === mood);
      for (let k = b.length - 1; k > 0; k--) { const j = Math.floor(Math.random() * (k + 1)); [b[k], b[j]] = [b[j], b[k]]; }
    }
    if (b[0] === last && b.length > 1) b.push(b.shift());
    return b.shift();
  }

  // ---------- one 16th ----------
  function play(c, s, bar, t) {
    const S = c.S, [parts, inBar, len, sec, lift] = section(S, bar), has = (p) => parts.includes(p), X = S.secs[sec];
    const D = X ? X.D : S.drums, c0 = X ? X.ch[inBar % X.ch.length] : S.ch[bar % S.ch.length], ch = lift ? { root: c0.root + lift, iv: c0.iv } : c0;
    const fill = !has("r") && inBar === len - 1 && s >= 12 && (has("s") || has("c"));
    const hit = (pat) => pat && pat[s] !== "." && pat[s] !== undefined ? ({ x: 0.8, X: 1, o: 0.4 }[pat[s]] || 0.8) : 0;
    if (s === 0 && inBar === 0 && bar > 0 && has("k")) { crash(c, t); if (section(S, bar - 1)[0].includes("r")) boom(c, t); }
    if (has("r")) {                                                          // the build: quarters, eighths, then sixteenths, louder and louder
      if (s === 0 && inBar === 0) riser(c, t, len * 16 * c.st);
      const p = (inBar * 16 + s) / (len * 16);
      if (s % (p < 0.5 ? 4 : p < 0.75 ? 2 : 1) === 0) snareD(c, t, 0.35 + 0.65 * p);
    }
    let v;
    if (has("k") && (v = hit(D.k)) && !(has("r") && inBar === len - 1)) kickD(c, t, v);
    if (has("s") && (v = hit(D.s)) && !fill) snareD(c, t, v);
    if (has("c") && (v = hit(D.c)) && !fill) clapD(c, t, v);
    if (fill) snareD(c, t, 0.35 + 0.15 * (s - 12));
    if (has("h") && (v = hit(D.h))) hatD(c, t, v, false);
    if (has("o") && (v = hit(D.o))) hatD(c, t, v, true);
    if (S.crackle && Math.random() < 0.4) crackle(c, t);
    const st = c.st;
    if (has("b")) {
      const bp = (X && X.bass) || S.bass.pat, x = bp[s];
      if (x && x !== "." && x !== "-") {
        let n = 1; while (bp[s + n] === "-") n++;
        const iv = { R: 0, O: 12, 5: 7, 3: ch.iv[1], 7: ch.iv[3] ?? 10 }[x] ?? 0;
        bassI(c, t, win(ch.root, 33) + iv, n * st);
      }
    }
    const tones = ch.iv.map((iv) => win(ch.root + iv, 55)).sort((a, b) => a - b);
    if (has("p")) {
      if (S.keys.inst === "pad") { if (s === 0) padI(c, t, tones, 16 * st); }
      else {
        const kp = (X && X.keys) || S.keys.pat, x = kp[s];
        if (x === "x") {
          let n = 1; while (kp[s + n] === "-") n++;
          if (S.keys.inst === "ep") for (const m of tones) epI(c, t, m, n * st, 0.55);
          else for (const m of tones) stabI(c, t, m + 12);
        }
      }
    }
    if (has("z")) {
      const zp = (X && X.brass) || S.brass, x = zp[s];
      if (x === "x") { let n = 1; while (zp[s + n] === "-") n++; for (const m of tones) brassI(c, t, m, Math.max(n, 2) * st, 0.8); }
    }
    if (has("a") && S.arp) {
      const x = ((X && X.arp) || S.arp.pat)[s];
      if (x && x !== ".") { const k = Number(x), up = tones.map((m) => win(m, 67)).sort((a, b) => a - b); pluckI(c, t, up[k % up.length] + 12 * Math.floor(k / up.length), st * 1.5); }
    }
    if (has("l")) {
      const mels = X ? X.mel : S.mel, mel = mels[inBar % mels.length], inst = X ? X.lead.inst : S.lead.inst;
      for (const [i, m0, n] of mel) if (i === s) {
        const m = m0 + lift, d = n * st;
        if (inst === "ep") epI(c, t, m, d, 0.9); else if (inst === "choir") choirI(c, t, m, d); else if (inst === "brass") { brassI(c, t, m, d, 1.3); brassI(c, t, m + 12, d, 0.9); } else leadI(c, t, m, d);
      }
    }
  }

  // ---------- the instruments (all send into the song's gain c.g; bass, keys and arpeggio through c.pump) ----------
  function envG(t, peak, a, d, dest) { const g = ac.createGain(); g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(peak, t + a); g.gain.exponentialRampToValueAtTime(0.0001, t + a + d); g.connect(dest); return g; }
  function osc(type, f, t, dur, dest, detune = 0) { const o = ac.createOscillator(); o.type = type; o.frequency.value = f; o.detune.value = detune; o.connect(dest); o.start(t); o.stop(t + dur + 0.1); return o; }
  function noise(t, dur, type, f, q, dest) {
    const s = ac.createBufferSource(), fl = ac.createBiquadFilter(); s.buffer = Sound.noise(); s.loop = true;
    fl.type = type; fl.frequency.value = f; fl.Q.value = q; s.connect(fl); fl.connect(dest); s.start(t, Math.random() * 1.5); s.stop(t + dur + 0.05);
  }
  function kickD(c, t, v) {
    const g = envG(t, 0.9 * v, 0.002, 0.3, c.g), o = osc("sine", 150, t, 0.35, g);
    o.frequency.setValueAtTime(150, t); o.frequency.exponentialRampToValueAtTime(46, t + 0.11);
    noise(t, 0.008, "highpass", 4000, 0.7, envG(t, 0.15 * v, 0.001, 0.008, c.g));
    if (c.S.pump) { const p = c.pump.gain; p.setValueAtTime(1, t); p.linearRampToValueAtTime(0.35, t + 0.01); p.linearRampToValueAtTime(1, t + 0.24); }
  }
  function snareD(c, t, v) {
    const g = envG(t, 0.35 * v, 0.001, 0.16, c.g); noise(t, 0.2, "bandpass", 1900, 0.7, g); Sound.send(g, 0.12);
    const o = osc("triangle", 190, t, 0.1, envG(t, 0.25 * v, 0.001, 0.08, c.g)); o.frequency.exponentialRampToValueAtTime(150, t + 0.08);
  }
  function clapD(c, t, v) {
    for (const d of [0, 0.011, 0.022]) noise(t + d, 0.012, "bandpass", 1300, 1.2, envG(t + d, 0.3 * v, 0.001, 0.01, c.g));
    const g = envG(t + 0.03, 0.28 * v, 0.002, 0.14, c.g); noise(t + 0.03, 0.16, "bandpass", 1300, 1.2, g); Sound.send(g, 0.2);
  }
  function hatD(c, t, v, open) { noise(t, open ? 0.25 : 0.05, "highpass", 7500, 0.7, envG(t, (open ? 0.1 : 0.12) * v, 0.001, open ? 0.2 : 0.035, c.g)); }
  function crash(c, t) { const g = envG(t, 0.1, 0.002, 1.3, c.g); noise(t, 1.4, "highpass", 5200, 0.5, g); Sound.send(g, 0.2); }
  function crackle(c, t) { const u = t + Math.random() * c.st; noise(u, 0.004, "highpass", 2500, 0.5, envG(u, 0.02 + Math.random() * 0.03, 0.0005, 0.003, c.g)); }
  function bassI(c, t, m, dur) {
    const f = ac.createBiquadFilter(), cut = c.S.bass.cut, d = Math.max(0.08, dur * 0.92);
    f.type = "lowpass"; f.Q.value = 5; f.frequency.setValueAtTime(cut * 2.2, t); f.frequency.exponentialRampToValueAtTime(cut * 0.5, t + 0.18);
    const g = ac.createGain(), pk = 0.3 * (c.S.bass.vol ?? 1) * (c.S.bass.grit ? 0.34 : 1); g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(pk, t + 0.006);
    g.gain.setValueAtTime(pk, t + d - 0.05); g.gain.exponentialRampToValueAtTime(0.0001, t + d); f.connect(g); g.connect(c.pump);
    osc("sawtooth", hz(m), t, d, f); osc("sine", hz(m), t, d, g);
    if (c.S.bass.grit) { osc("sawtooth", hz(m), t, d, f, 16); osc("square", hz(m), t, d, f, -14); }
  }
  function padI(c, t, notes, dur) {
    const f = ac.createBiquadFilter(), g = ac.createGain();
    f.type = "lowpass"; f.frequency.setValueAtTime(700, t); f.frequency.linearRampToValueAtTime(1500, t + dur * 0.6); f.Q.value = 0.7;
    g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(0.045, t + 0.35); g.gain.setValueAtTime(0.045, t + dur - 0.1); g.gain.linearRampToValueAtTime(0.0001, t + dur + 0.5);
    f.connect(g); g.connect(c.pump); Sound.send(g, 0.4);
    for (const m of notes) for (const det of [-7, 7]) osc("sawtooth", hz(m), t, dur + 0.5, f, det);
  }
  // an electric piano: a sine bent by another at the same pitch whose depth dies away (bright attack, round sustain)
  function epI(c, t, m, dur, v) {
    const f0 = hz(m), car = ac.createOscillator(), mod = ac.createOscillator(), idx = ac.createGain(), d = dur + 0.4;
    const g = envG(t, 0.11 * v, 0.004, d, c.pump); Sound.send(g, 0.25);
    if (v > 0.8) { const x = ac.createGain(); x.gain.value = 0.25; g.connect(x); x.connect(c.dl); }   // the melody gets an echo
    car.frequency.value = f0; mod.frequency.value = f0; idx.gain.setValueAtTime(f0 * 1.6, t); idx.gain.exponentialRampToValueAtTime(f0 * 0.15, t + 0.5);
    mod.connect(idx); idx.connect(car.frequency); car.connect(g);
    car.start(t); mod.start(t); car.stop(t + d + 0.1); mod.stop(t + d + 0.1);
  }
  function stabI(c, t, m) {
    const f = ac.createBiquadFilter(); f.type = "lowpass"; f.Q.value = 3; f.frequency.setValueAtTime(3200, t); f.frequency.exponentialRampToValueAtTime(600, t + 0.12);
    f.connect(envG(t, 0.05, 0.003, 0.16, c.pump));
    osc("sawtooth", hz(m), t, 0.2, f); osc("square", hz(m), t, 0.2, f, 5);
  }
  function pluckI(c, t, m, dur) {
    const f = ac.createBiquadFilter(); f.type = "lowpass"; f.Q.value = 2; f.frequency.setValueAtTime(4200, t); f.frequency.exponentialRampToValueAtTime(700, t + 0.16);
    const g = envG(t, 0.06, 0.002, Math.max(0.15, dur), c.pump); f.connect(g);
    const x = ac.createGain(); x.gain.value = 0.45; g.connect(x); x.connect(c.dl);
    osc("square", hz(m), t, Math.max(0.15, dur) + 0.05, f);
  }
  function leadI(c, t, m, dur) {
    const f = ac.createBiquadFilter(), g = ac.createGain(), d = Math.max(0.1, dur * 0.95);
    f.type = "lowpass"; f.Q.value = 1.4; f.frequency.setValueAtTime(1800, t); f.frequency.exponentialRampToValueAtTime(3400, t + 0.04); f.frequency.exponentialRampToValueAtTime(2200, t + 0.3);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.075, t + 0.015); g.gain.exponentialRampToValueAtTime(0.055, t + 0.15);
    g.gain.setValueAtTime(0.055, t + d - 0.04); g.gain.exponentialRampToValueAtTime(0.0001, t + d + 0.12);
    f.connect(g); g.connect(c.g); Sound.send(g, 0.25);
    const x = ac.createGain(); x.gain.value = 0.3; g.connect(x); x.connect(c.dl);
    const vib = ac.createOscillator(), vd = ac.createGain(); vib.frequency.value = 5.5;
    vd.gain.setValueAtTime(0, t); vd.gain.linearRampToValueAtTime(0, t + 0.18); vd.gain.linearRampToValueAtTime(14, t + 0.45); vib.connect(vd);
    for (const [type, det] of [["sawtooth", -9], ["sawtooth", 9], ["triangle", 0]]) { const o = osc(type, hz(m), t, d + 0.15, f, det); vd.connect(o.detune); }
    vib.start(t); vib.stop(t + d + 0.25);
  }
  // a brass section: saws whose filter opens with the breath
  function brassI(c, t, m, dur, v) {
    const f = ac.createBiquadFilter(), g = ac.createGain(), d = Math.max(0.12, dur * 0.9), pk = 0.075 * v;
    f.type = "lowpass"; f.Q.value = 1.2; f.frequency.setValueAtTime(500, t); f.frequency.exponentialRampToValueAtTime(3600, t + 0.05); f.frequency.exponentialRampToValueAtTime(1700, t + 0.25);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(pk, t + 0.025); g.gain.setValueAtTime(pk, t + d - 0.04); g.gain.exponentialRampToValueAtTime(0.0001, t + d + 0.08);
    f.connect(g); g.connect(c.g); Sound.send(g, 0.25);
    for (const det of [-11, 0, 11]) osc("sawtooth", hz(m), t, d + 0.1, f, det);
  }
  // a crowd singing "oh": detuned saws, an octave of them, through the two resonances of the vowel
  function choirI(c, t, m, dur) {
    const g = ac.createGain(), src = ac.createGain(), d = Math.max(0.14, dur * 0.95);
    g.gain.setValueAtTime(0.0001, t); g.gain.linearRampToValueAtTime(0.16, t + 0.05); g.gain.setValueAtTime(0.16, t + d - 0.04); g.gain.linearRampToValueAtTime(0.0001, t + d + 0.16);
    for (const [fr, q, a] of [[480, 3, 1], [880, 4, 0.8], [2600, 5, 0.18]]) {
      const f = ac.createBiquadFilter(), x = ac.createGain(); f.type = "bandpass"; f.frequency.value = fr; f.Q.value = q; x.gain.value = a; src.connect(f); f.connect(x); x.connect(g);
    }
    g.connect(c.g); Sound.send(g, 0.5);
    for (const [o, dets] of [[0, [-22, -8, 9, 21]], [-12, [-12, 13]]])
      for (const det of dets) { const v = osc("sawtooth", hz(m + o), t, d + 0.2, src, det + Math.random() * 6 - 3); v.detune.setValueAtTime(det - 45, t); v.detune.linearRampToValueAtTime(det, t + 0.07); }
  }
  // the sweep up to a drop, and the drop's low boom
  function riser(c, t, dur) {
    const f = ac.createBiquadFilter(), g = ac.createGain(), s = ac.createBufferSource();
    s.buffer = Sound.noise(); s.loop = true; f.type = "bandpass"; f.Q.value = 1.6; f.frequency.setValueAtTime(350, t); f.frequency.exponentialRampToValueAtTime(7500, t + dur);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.45, t + dur); g.gain.linearRampToValueAtTime(0.0001, t + dur + 0.03);
    s.connect(f); f.connect(g); g.connect(c.g); Sound.send(g, 0.2); s.start(t); s.stop(t + dur + 0.1);
  }
  function boom(c, t) { const o = osc("sine", 95, t, 1, envG(t, 0.45, 0.004, 0.9, c.g)); o.frequency.setValueAtTime(95, t); o.frequency.exponentialRampToValueAtTime(34, t + 0.6); }

  // ---------- control ----------
  function canPlay() { return want && !hidden && Sound.on && Sound.musicOn && Sound.running; }
  function startNow(i) {
    ac = Sound.ctx(); if (!ac) return;
    if (!out) out = Sound.bus("music");
    clearTimeout(startT); startT = 0;
    if (cur) end(cur, mood === "hype" ? 0.6 : 1.2);
    cur = begin(i ?? pick(), ac.currentTime + 0.1);
    if (!timer) timer = setInterval(tick, TICK);
    tick();
  }
  function halt(fade) {
    clearTimeout(startT); startT = 0;
    if (cur) end(cur, fade);
    cur = null;
    if (timer) { clearInterval(timer); timer = 0; }
  }
  // start (or keep) the music if it may play now; stop it if it may not; change the song if the mood changed. Called after every
  // switch / route / unlock.
  function refresh() {
    if (!canPlay()) { if (cur || startT) halt(0.8); return; }
    if (cur && cur.S.mood === mood) { clearTimeout(startT); startT = 0; return; }           // back before the other mood took over
    if (startT) return;
    startT = setTimeout(() => { startT = 0; if (canPlay() && cur?.S.mood !== mood) startNow(); },
      !cur ? 350 : mood === "hype" ? TO_HYPE : TO_MENU);                                    // a page that only flashes by stays quiet
  }
  document.addEventListener("visibilitychange", () => {
    hidden = document.hidden;
    if (hidden) halt(0.3);
    else refresh();
  });
  Sound.onChange(() => refresh());

  return {
    play(m = "menu") { want = true; mood = m; refresh(); },                  // the Game pages around a match: "menu", or "hype" just before one
    stop(fade = 0.8) { want = false; halt(fade); },                          // a match, or the Lab
    next() { want = true; if (Sound.running && Sound.musicOn) startNow(); },   // another song of this mood now
    song(i) { want = true; mood = SONGS[i].mood; if (Sound.running) startNow(i); },   // a given song (the sound test page)
    refresh,
    get songs() { return SONGS.map((s) => ({ name: s.name, mood: s.mood })); },
    get playing() { return cur ? cur.S.name : ""; },
  };
})();
