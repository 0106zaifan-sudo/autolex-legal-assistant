import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react';
import { Check, ChevronDown } from 'lucide-react';

export type SelectChoice = {value: string; label: string};

type Props = {
  label: string;
  value: string;
  options: SelectChoice[];
  onChange: (value: string) => void;
  className?: string;
  disabled?: boolean;
};

/**
 * An accessible, dependency-free listbox for the small fixed option sets in
 * AutoClaim. Native <select> stays available in the legacy Streamlit UI.
 *
 * - Click-away and Escape close without changing the selection.
 * - Up/Down/Home/End navigate; Enter/Space commit the focused option.
 * - Roving focus avoids keyboard traps and supports reduced-motion users.
 * - No portal: menus remain within the form's stacking and clipping context.
 */
export function SelectMenu({label, value, options, onChange, className = '', disabled = false}: Props) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const choices = useRef<(HTMLButtonElement | null)[]>([]);
  const selected = Math.max(0, options.findIndex(option => option.value === value));

  useEffect(() => {
    if (!open) return;
    const closeOutside = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', closeOutside);
    return () => document.removeEventListener('pointerdown', closeOutside);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    choices.current[active]?.focus();
  }, [active, open]);

  const start = () => { setActive(selected); setOpen(true); };
  const choose = (index: number) => {
    const item = options[index];
    if (!item) return;
    if (item.value !== value) onChange(item.value);
    setOpen(false);
    trigger.current?.focus();
  };
  const keyOnTrigger = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (disabled) return;
    if (['ArrowDown','ArrowUp','Home','End','Enter',' '].includes(event.key)) {
      event.preventDefault();
      const index = event.key === 'Home' ? 0 : event.key === 'End' ? options.length - 1 :
        event.key === 'ArrowUp' ? Math.max(0, selected - 1) :
        event.key === 'ArrowDown' ? Math.min(options.length - 1, selected + 1) : selected;
      setActive(index);
      setOpen(true);
    }
  };
  const keyOnOption = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const next = event.key === 'ArrowDown' ? Math.min(options.length - 1, index + 1) :
      event.key === 'ArrowUp' ? Math.max(0, index - 1) :
      event.key === 'Home' ? 0 : event.key === 'End' ? options.length - 1 : -1;
    if (next >= 0) { event.preventDefault(); setActive(next); }
    else if (event.key === 'Escape' || event.key === 'Tab') {
      if (event.key === 'Escape') event.preventDefault();
      setOpen(false);
      if (event.key === 'Escape') trigger.current?.focus();
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      choose(index);
    }
  };
  return <div className={'select-field ' + className} ref={root}>
    <span className="select-label" id={id + '-label'}>{label}</span>
    <button type="button" className="select-trigger" ref={trigger}
      aria-label={label} aria-haspopup="listbox" aria-expanded={open}
      aria-controls={id + '-list'} disabled={disabled}
      onClick={() => open ? setOpen(false) : start()} onKeyDown={keyOnTrigger}>
      <span className="select-value">{options[selected]?.label || '请选择'}</span>
      <ChevronDown size={18} aria-hidden="true" className={'select-chevron' + (open ? ' up' : '')}/>
    </button>
    {open && <div className="select-popover" role="listbox" id={id + '-list'} aria-labelledby={id + '-label'}>
      {options.map((option, index) => <button type="button" role="option"
        key={option.value} aria-selected={option.value === value} tabIndex={-1}
        ref={node => { choices.current[index] = node; }}
        onMouseMove={() => { if (active !== index) setActive(index); }}
        onKeyDown={event => keyOnOption(event, index)}
        onClick={() => choose(index)}
        className={'select-option' + (option.value === value ? ' chosen' : '') + (index === active ? ' active' : '')}>
        <span>{option.label}</span>{option.value === value && <Check size={17} aria-hidden="true"/>}
      </button>)}
    </div>}
  </div>;
}
