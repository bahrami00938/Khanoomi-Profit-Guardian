"""One-shot focus on the active analysis, including after Streamlit reruns."""
import streamlit.components.v1 as components

def focus_response(generating=False):
    selector='.st-key-financial_generation' if generating else '.st-key-financial_transcript'
    # No user content enters the script. Retry only while React mounts the target;
    # stop once positioned, or immediately if the user scrolls manually.
    script="""<script>
    (() => {
      const doc = window.parent.document;
      const key = '__financialResponseScroll';
      if (window.parent[key]) window.parent[key]();
      let stopped = false, timer, passes = 0;
      const stop = () => {
        stopped = true; clearTimeout(timer);
        doc.removeEventListener('wheel', stop);
        doc.removeEventListener('touchstart', stop);
        doc.removeEventListener('keydown', onKey);
      };
      const onKey = e => { if (['ArrowUp','ArrowDown','PageUp','PageDown','Home','End'].includes(e.key)) stop(); };
      window.parent[key] = stop;
      doc.addEventListener('wheel', stop, {passive:true});
      doc.addEventListener('touchstart', stop, {passive:true});
      doc.addEventListener('keydown', onKey);
      const focus = () => {
        if (stopped) return;
        const container = doc.querySelector(SELECTOR);
        const target = container && (SELECTOR === '.st-key-financial_transcript'
          ? (container.querySelectorAll('[data-testid="stChatMessage"]')[1] || container)
          : container);
        if (target && target.getBoundingClientRect().height > 0) {
          target.style.scrollMarginTop = '80px';
          target.scrollIntoView({block:'start', behavior:'instant'});
          // A short second pass allows Streamlit's own rerun restoration to settle.
          if (++passes >= 3) { stop(); return; }
        }
        if (Date.now() - started > 4000) { stop(); return; }
        timer = setTimeout(focus, 180);
      };
      const started = Date.now(); focus();
    })();
    </script>""".replace('SELECTOR',__import__('json').dumps(selector))
    components.html(script,height=0,scrolling=False)
