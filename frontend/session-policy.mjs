export function sessionFailureAction(status) {
  return status === 401 ? "sign-out" : "preserve";
}

export function sessionFailureMessage(status) {
  if (status === 403) {
    return "Your session is active, but this request is not authorised.";
  }
  if (status === 500 || status === 503 || status == null) {
    return "The service is temporarily unavailable. Your session is still active.";
  }
  return `The session could not be verified (HTTP ${status}). Your session is still active.`;
}
