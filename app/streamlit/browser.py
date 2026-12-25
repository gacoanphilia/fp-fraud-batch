"""Sedikit JavaScript untuk hal yang tidak bisa dilakukan Streamlit atau CSS sendiri."""
import streamlit as st


def to_top_button(label: str):
    """Tombol panah di pojok kanan bawah. Muncul setelah halaman digulir."""
    st.html(f'''<button class="totop" type="button" aria-label="{label}" title="{label}"><span class="ms">keyboard_arrow_up</span></button>
<script>
(() => {{
  const main = document.querySelector('[data-testid="stMain"]');
  const button = () => document.querySelector('.totop');
  if (!main) return;
  const update = () => button()?.classList.toggle('show', main.scrollTop > 300);
  button().onclick = () => main.scrollTo({{ top: 0, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }});
  if (window.__totop) main.removeEventListener('scroll', window.__totop);
  window.__totop = update;
  main.addEventListener('scroll', update, {{ passive: true }});
  update();
}})();
</script>''', unsafe_allow_javascript=True)


def close_menu_on_phone(nth: int):
    """Di layar HP panel menutupi isi halaman, jadi ditutup setelah halaman dipilih. Isi halaman dimulai dari atas.
    nth membuat isinya selalu beda; skrip yang sama persis tidak dijalankan lagi oleh browser."""
    st.html(f"""<script>// {nth}
document.querySelector('[data-testid="stMain"]')?.scrollTo(0, 0);
if (innerWidth < 768) document.querySelector('[data-testid="stSidebar"][aria-expanded="true"] [data-testid="stSidebarCollapseButton"] button')?.click();
</script>""", unsafe_allow_javascript=True)
