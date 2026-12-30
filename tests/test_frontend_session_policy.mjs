import assert from "node:assert/strict";
import test from "node:test";
import {
  sessionFailureAction,
  sessionFailureMessage,
} from "../frontend/session-policy.mjs";

test("only an unauthenticated response ends the local session", () => {
  assert.equal(sessionFailureAction(401), "sign-out");
  for (const status of [403, 500, 503, undefined]) {
    assert.equal(sessionFailureAction(status), "preserve");
  }
});

test("session restoration reports permission and service failures distinctly", () => {
  assert.match(sessionFailureMessage(403), /not authorised/i);
  assert.match(sessionFailureMessage(500), /session is still active/i);
  assert.match(sessionFailureMessage(503), /session is still active/i);
});
