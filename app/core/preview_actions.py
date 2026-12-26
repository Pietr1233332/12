"""Safe JavaScript snippets used by the local preview automation tools."""

from __future__ import annotations

import json


def _checked_selector(selector: str) -> str:
    selector = str(selector or "").strip()
    if not selector:
        raise ValueError("Selektor CSS nie może być pusty.")
    if len(selector) > 500:
        raise ValueError("Selektor CSS przekracza limit 500 znaków.")
    return selector


def build_inspect_script() -> str:
    """Return a read-only DOM summary without collecting field values or secrets."""
    return r"""(() => {
      const clean = (s, n=500) => (s || '').replace(/\s+/g, ' ').trim().slice(0, n);
      const selectorFor = (el) => {
        if (el.id) return '#' + CSS.escape(el.id);
        if (el.getAttribute('data-testid')) return '[data-testid="' + CSS.escape(el.getAttribute('data-testid')) + '"]';
        if (el.getAttribute('name')) return el.tagName.toLowerCase() + '[name="' + CSS.escape(el.getAttribute('name')) + '"]';
        const parts = [];
        let node = el;
        while (node && node.nodeType === 1 && node !== document.body) {
          let part = node.tagName.toLowerCase();
          if (node.id) { part += '#' + CSS.escape(node.id); parts.unshift(part); break; }
          const parent = node.parentElement;
          if (parent) {
            const sameTag = Array.from(parent.children).filter(child => child.tagName === node.tagName);
            if (sameTag.length > 1) part += ':nth-of-type(' + (sameTag.indexOf(node) + 1) + ')';
          }
          parts.unshift(part);
          node = parent;
        }
        return parts.join(' > ');
      };
      const nodes = Array.from(document.querySelectorAll(
        'button, a[href], input:not([type=password]):not([type=file]), textarea, select, [role=button], [contenteditable=true]'
      )).slice(0, 60).map((el, i) => ({
        index: i,
        tag: el.tagName.toLowerCase(),
        type: el.getAttribute('type') || '',
        text: clean(el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder'), 100),
        id: el.id || '',
        className: typeof el.className === 'string' ? clean(el.className, 100) : '',
        name: el.getAttribute('name') || '',
        selector: selectorFor(el)
      }));
      return {
        title: document.title,
        url: location.href,
        readyState: document.readyState,
        viewport: { width: innerWidth, height: innerHeight, scrollY: scrollY },
        bodyText: clean(document.body ? document.body.innerText : '', 8000),
        interactiveElements: nodes
      };
    })()"""


def build_click_script(selector: str) -> str:
    selector_json = json.dumps(_checked_selector(selector), ensure_ascii=False)
    return f"""(() => {{
      const selector = {selector_json};
      let el;
      try {{ el = document.querySelector(selector); }}
      catch (error) {{ return {{ok:false, error:'Nieprawidłowy selektor CSS: ' + error.message}}; }}
      if (!el) return {{ok:false, error:'Nie znaleziono elementu: ' + selector}};
      if (el.disabled || el.getAttribute('aria-disabled') === 'true')
        return {{ok:false, error:'Element jest nieaktywny.'}};
      el.scrollIntoView({{block:'center', inline:'center', behavior:'auto'}});
      el.click();
      return {{ok:true, tag:el.tagName.toLowerCase(), text:(el.innerText || el.getAttribute('aria-label') || '').trim().slice(0,160), selector}};
    }})()"""


def build_type_script(selector: str, value: str) -> str:
    selector_json = json.dumps(_checked_selector(selector), ensure_ascii=False)
    value = str(value)
    if len(value) > 5000:
        raise ValueError("Tekst do wpisania przekracza limit 5000 znaków.")
    value_json = json.dumps(value, ensure_ascii=False)
    return f"""(() => {{
      const selector = {selector_json};
      const value = {value_json};
      let el;
      try {{ el = document.querySelector(selector); }}
      catch (error) {{ return {{ok:false, error:'Nieprawidłowy selektor CSS: ' + error.message}}; }}
      if (!el) return {{ok:false, error:'Nie znaleziono elementu: ' + selector}};
      const tag = el.tagName.toLowerCase();
      const type = (el.getAttribute('type') || '').toLowerCase();
      if (type === 'password' || type === 'file' || type === 'hidden')
        return {{ok:false, error:'Ze względów bezpieczeństwa nie można wpisywać do tego typu pola.'}};
      const allowedTypes = ['', 'text', 'search', 'email', 'url', 'tel', 'number'];
      if (tag === 'input' && !allowedTypes.includes(type))
        return {{ok:false, error:'Ten typ pola nie obsługuje bezpiecznego wpisywania tekstu.'}};
      if (!(tag === 'input' || tag === 'textarea' || el.isContentEditable))
        return {{ok:false, error:'Element nie jest edytowalnym polem tekstowym.'}};
      if (tag === 'input') {{
        const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
        setter.call(el, value);
      }} else if (tag === 'textarea') {{
        const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
        setter.call(el, value);
      }} else {{ el.textContent = value; }}
      el.dispatchEvent(new InputEvent('input', {{bubbles:true, inputType:'insertText', data:value}}));
      el.dispatchEvent(new Event('change', {{bubbles:true}}));
      el.focus();
      return {{ok:true, tag, selector, characters:value.length}};
    }})()"""
