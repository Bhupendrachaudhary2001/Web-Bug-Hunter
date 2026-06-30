"""Form validation testing.

Strategy: prefer the HTML5 Constraint Validation API (checkValidity / validity)
so we can probe edge cases WITHOUT actually submitting data to the server (no
side effects). We additionally type a few hostile values (emoji, special chars,
very long strings) into the first text field and watch for new console errors.

Forms containing password fields are treated as auth/login and skipped per the
agent's scope rules. Real submission of valid data (to verify a success message)
is only performed when explicitly enabled via config.submit_valid_forms.
"""

from __future__ import annotations

from ..models import Category, Issue, PageResult, Severity

EMOJI = "Tn\U0001F600\U0001F4A9\U0001F680test"
SPECIAL = "<script>'\";`{}[]|\\&%$#@!~*"
LONG = "A" * 5000

# Analyze every form's fields using the constraint validation API.
_FORM_JS = r"""
() => {
  const forms = Array.from(document.querySelectorAll('form'));
  const out = [];

  const roleOf = (el) => {
    const t = (el.getAttribute('type') || el.type || 'text').toLowerCase();
    const hint = ((el.name || '') + ' ' + (el.id || '') + ' ' +
                  (el.getAttribute('placeholder') || '') + ' ' +
                  (el.getAttribute('autocomplete') || '')).toLowerCase();
    if (t === 'email' || /e-?mail/.test(hint)) return 'email';
    if (t === 'tel' || /phone|mobile|\btel\b|contact.?number/.test(hint)) return 'phone';
    if (t === 'number') return 'number';
    if (t === 'url' || /website|\burl\b/.test(hint)) return 'url';
    if (t === 'password') return 'password';
    return t;
  };

  const probe = (el, value) => {
    const orig = el.value;
    try {
      el.value = value;
      const ok = typeof el.checkValidity === 'function' ? el.checkValidity() : true;
      el.value = orig;
      return ok;
    } catch (e) { el.value = orig; return true; }
  };

  forms.forEach((form, idx) => {
    const controls = Array.from(form.querySelectorAll('input, textarea, select'))
      .filter(el => {
        const t = (el.type || '').toLowerCase();
        return !['hidden', 'submit', 'button', 'reset', 'image'].includes(t);
      });

    const hasPassword = controls.some(el => (el.type || '').toLowerCase() === 'password');
    const hasRequired = controls.some(el => el.required);
    const hasSubmit = !!form.querySelector(
      'button:not([type=button]), input[type=submit], button[type=submit]');

    const fields = controls.map(el => {
      const role = roleOf(el);
      const type = (el.getAttribute('type') || el.type || 'text').toLowerCase();
      const f = {
        name: el.name || el.id || '(unnamed)',
        tag: el.tagName.toLowerCase(),
        type, role,
        required: !!el.required,
        hasPattern: !!el.getAttribute('pattern'),
        maxlength: el.maxLength && el.maxLength > 0 ? el.maxLength : null,
        minlength: el.minLength && el.minLength > 0 ? el.minLength : null,
        emailAcceptsInvalid: null,
        phoneAcceptsAlpha: null,
        phoneAcceptsShort: null,
      };
      if (role === 'email') {
        f.emailAcceptsInvalid = probe(el, 'plainaddress');
      }
      if (role === 'phone') {
        f.phoneAcceptsAlpha = probe(el, 'abcdefghij');
        f.phoneAcceptsShort = probe(el, '12');
      }
      return f;
    });

    out.push({
      index: idx,
      action: form.getAttribute('action') || '(none)',
      method: (form.getAttribute('method') || 'get').toLowerCase(),
      hasPassword, hasRequired, hasSubmit,
      fieldCount: controls.length,
      hasErrorContainer: !!form.querySelector(
        '.error,.invalid,.field-error,.help-block,[role=alert],[aria-invalid]'),
      fields,
    });
  });

  return out;
}
"""


def _form_label(form):
    return "form #{} (action={}, method={})".format(
        form["index"] + 1, form["action"], form["method"].upper())


async def _robustness_typing(page, form_index, result, ctx):
    """Type hostile values into the first text field; flag new console errors."""
    url = result.url
    try:
        locator = page.locator("form").nth(form_index).locator(
            "input:not([type]),input[type=text],input[type=search],textarea")
        count = await locator.count()
        if count == 0:
            return
        field = locator.first
    except Exception:
        return

    for label, value in (("emoji", EMOJI), ("special characters", SPECIAL),
                         ("a 5000-char string", LONG)):
        before = len(ctx.console)
        try:
            await field.fill("")
            await field.fill(value)
            await page.wait_for_timeout(120)
        except Exception:
            continue
        new_errors = [m for m in ctx.console[before:]
                      if m["type"] in ("error", "pageerror")]
        if new_errors:
            result.add(Issue(
                Category.FORM_VALIDATION, url,
                "Typing {} into a field of form #{} triggered a console error.".format(
                    label, form_index + 1),
                Severity.MEDIUM,
                repro_steps="Error: {}".format(new_errors[0]["text"][:200])))

    try:
        await field.fill("")
    except Exception:
        pass


async def run(page, result: PageResult, config, ctx) -> None:
    if not config.test_forms:
        return
    url = result.url
    try:
        forms = await page.evaluate(_FORM_JS)
    except Exception:
        return

    if not forms:
        return

    for form in forms:
        label = _form_label(form)

        if form["hasPassword"] and config.skip_auth_forms:
            ctx.note_skip(
                "{} :: {}".format(url, label),
                "contains password field (auth/login - out of scope)")
            continue

        if form["fieldCount"] == 0:
            continue

        # Required-field / empty-submission validation.
        if not form["hasRequired"]:
            result.add(Issue(
                Category.FORM_VALIDATION, url,
                "{} has no required fields; empty submission is not prevented client-side."
                .format(label),
                Severity.LOW,
                repro_steps="Submit the form with all fields empty; no field is marked required."))

        # Field-specific edge cases.
        for f in form["fields"]:
            fname = f["name"]
            if f["role"] == "email":
                if f["type"] != "email" and not f["hasPattern"]:
                    result.add(Issue(
                        Category.FORM_VALIDATION, url,
                        "Email field '{}' uses type='{}' with no format validation.".format(
                            fname, f["type"]),
                        Severity.MEDIUM,
                        repro_steps="Enter 'plainaddress'; it is accepted as a valid email."))
                elif f["emailAcceptsInvalid"]:
                    result.add(Issue(
                        Category.FORM_VALIDATION, url,
                        "Email field '{}' accepts an invalid format.".format(fname),
                        Severity.MEDIUM,
                        repro_steps="Enter 'plainaddress'; checkValidity() returns true."))

            if f["role"] == "phone":
                if f["phoneAcceptsAlpha"]:
                    result.add(Issue(
                        Category.FORM_VALIDATION, url,
                        "Phone field '{}' accepts non-numeric input.".format(fname),
                        Severity.MEDIUM,
                        repro_steps="Enter 'abcdefghij'; it is accepted (no pattern/type=tel constraint)."))
                if f["phoneAcceptsShort"] and not (f["minlength"] or f["hasPattern"]):
                    result.add(Issue(
                        Category.FORM_VALIDATION, url,
                        "Phone field '{}' accepts wrong digit-count (e.g. '12').".format(fname),
                        Severity.LOW,
                        repro_steps="Enter '12'; no minlength/pattern enforces digit count."))

            # Free-text fields with no length cap accept extremely long strings.
            if f["tag"] == "textarea" or f["type"] in ("text", "search", "url"):
                if not f["maxlength"]:
                    result.add(Issue(
                        Category.FORM_VALIDATION, url,
                        "Field '{}' has no maxlength; accepts extremely long input.".format(fname),
                        Severity.LOW,
                        repro_steps="Paste a 5000-character string; it is accepted without limit."))

        # Hostile input typing (emoji / special chars / very long) with console watch.
        await _robustness_typing(page, form["index"], result, ctx)

        # Notification / confirmation feedback.
        if not form["hasErrorContainer"]:
            result.add(Issue(
                Category.NOTIFICATIONS, url,
                "{} appears to lack any inline error/confirmation container.".format(label),
                Severity.LOW,
                repro_steps="No .error/.invalid/[role=alert]/[aria-invalid] element found in the form; "
                            "users may receive no feedback on submit."))

    if not config.submit_valid_forms:
        ctx.note_limitation(
            "Success/confirmation message verification on {} was skipped to avoid "
            "submitting real data. Re-run with --submit-forms to verify confirmations."
            .format(url))
