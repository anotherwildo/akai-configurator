// Minimal stand-in for Bitwig's controller API: loads a generated script, runs
// init(), feeds it MIDI and prints the API calls it makes.
const fs = require("fs");
const vm = require("vm");
const calls = [];
const observers = [];

function stub(path) {
  const fn = function () {};
  return new Proxy(fn, {
    get(_, prop) {
      if (prop === "toString" || prop === Symbol.toPrimitive) return () => path;
      return function (...args) {
        const p = `${path}.${String(prop)}(${args.filter(a => typeof a !== "function").map(a => JSON.stringify(a)).join(",")})`;
        if (/^(set|inc|toggle|scrollPage|selectInMixer|sendMidi|sendSysex|stop|launch|undo|redo|tapTempo|record|selectPrevious|selectNext)/.test(String(prop))) calls.push(p);
        args.filter(a => typeof a === "function").forEach(cb => observers.push([p, cb]));
        return stub(p);
      };
    },
  });
}

const host = stub("host");
let midiCb;
const sandbox = {
  host: new Proxy({}, {
    get(_, prop) {
      if (prop === "getMidiInPort") return () => ({
        setMidiCallback: cb => { midiCb = cb; },
        createNoteInput: (...a) => { calls.push("createNoteInput(" + a.join(",") + ")"); return stub("noteInput"); },
      });
      return host[prop];
    },
  }),
  loadAPI: v => calls.push("loadAPI(" + v + ")"),
  println: console.log,
};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), sandbox);
vm.runInContext("init()", sandbox);
calls.length = 0;
// fire every observer with true, then flush
observers.forEach(([, cb]) => { try { cb(true); } catch (e) {} });
vm.runInContext("flush()", sandbox);
const ledCalls = calls.splice(0).length;
for (const msg of JSON.parse(process.argv[3])) { midiCb(...msg); }
console.log(JSON.stringify({ ledCalls, calls }, null, 1));
