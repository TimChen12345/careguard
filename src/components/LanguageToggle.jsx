'use client'
export function LanguageToggle({ language, onChange }) {
  const zh = language === 'zh'
  return <button type="button" className="language-toggle" onClick={() => onChange(zh ? 'en' : 'zh')} aria-label={zh ? '切换为英文' : 'Switch to Chinese'}>
    <span className={zh ? '' : 'active'}>EN</span><span>/</span><span className={zh ? 'active' : ''}>中文</span>
  </button>
}
