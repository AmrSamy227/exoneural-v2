import React, { useState, useRef, useEffect, useCallback } from 'react';
import { createPortal } from 'react-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { ChevronDown, Check } from 'lucide-react';

export interface SelectOption<T extends string = string> {
  value: T;
  label: string;
}

interface CustomSelectProps<T extends string = string> {
  id?: string;
  value: T;
  onChange: (value: T) => void;
  options: SelectOption<T>[];
  ariaLabel?: string;
  variant?: 'panel' | 'hero';
  leftIcon?: React.ReactNode;
  className?: string;
}

export function CustomSelect<T extends string = string>({
  id,
  value,
  onChange,
  options,
  ariaLabel,
  variant = 'panel',
  leftIcon,
  className = '',
}: CustomSelectProps<T>) {
  const [open, setOpen] = useState(false);
  const [coords, setCoords] = useState<{
    top: number;
    left: number;
    width: number;
    openUpward: boolean;
  }>({ top: 0, left: 0, width: 200, openUpward: false });

  const triggerRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  const selectedOption = options.find((o) => o.value === value) || options[0];

  const updatePosition = useCallback(() => {
    if (!triggerRef.current) return;
    const rect = triggerRef.current.getBoundingClientRect();
    const estimatedHeight = Math.min(260, options.length * 40 + 12);
    const spaceBelow = window.innerHeight - rect.bottom;
    const openUpward = spaceBelow < estimatedHeight && rect.top > estimatedHeight;

    setCoords({
      top: openUpward ? rect.top - 6 : rect.bottom + 6,
      left: rect.left,
      width: Math.max(rect.width, 160),
      openUpward,
    });
  }, [options.length]);

  const toggleOpen = () => {
    if (!open) {
      updatePosition();
    }
    setOpen((prev) => !prev);
  };

  useEffect(() => {
    if (!open) return;

    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node;
      if (
        triggerRef.current?.contains(target) ||
        menuRef.current?.contains(target)
      ) {
        return;
      }
      setOpen(false);
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };

    const handleReposition = () => updatePosition();

    document.addEventListener('mousedown', handleClickOutside);
    document.addEventListener('keydown', handleKeyDown);
    window.addEventListener('resize', handleReposition);
    window.addEventListener('scroll', handleReposition, true);

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('resize', handleReposition);
      window.removeEventListener('scroll', handleReposition, true);
    };
  }, [open, updatePosition]);

  const handleSelect = (optValue: T) => {
    onChange(optValue);
    setOpen(false);
    triggerRef.current?.focus();
  };

  const isHero = variant === 'hero';

  const triggerClasses = isHero
    ? `w-full flex items-center justify-between gap-2 bg-transparent font-display text-xs sm:text-base uppercase tracking-[0.06em] font-semibold text-white focus:outline-none cursor-pointer text-left ${className}`
    : `w-full flex items-center justify-between gap-2 px-3 py-2.5 bg-white/[0.03] hover:bg-white/[0.05] border border-white/10 hover:border-white/25 rounded-lg text-xs sm:text-sm text-[var(--text-primary)] focus:border-[var(--accent)] focus:outline-none transition-colors cursor-pointer text-left ${className}`;

  const menu = (
    <AnimatePresence>
      {open && (
        <motion.div
          ref={menuRef}
          role="listbox"
          aria-labelledby={id}
          initial={{ opacity: 0, y: coords.openUpward ? 6 : -6, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: coords.openUpward ? 4 : -4, scale: 0.98 }}
          transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
          style={{
            position: 'fixed',
            top: coords.openUpward ? undefined : coords.top,
            bottom: coords.openUpward ? window.innerHeight - coords.top : undefined,
            left: coords.left,
            width: coords.width,
            zIndex: 120,
          }}
          className="bg-[#070D1B]/95 backdrop-blur-xl border border-white/20 rounded-xl p-1.5 shadow-[0_18px_48px_rgba(2,8,20,0.8)] max-h-64 overflow-y-auto"
        >
          {options.map((opt) => {
            const isSelected = opt.value === value;
            return (
              <button
                key={opt.value}
                type="button"
                role="option"
                aria-selected={isSelected}
                onClick={() => handleSelect(opt.value)}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2 rounded-lg text-left transition-colors ${
                  isHero
                    ? 'font-display uppercase tracking-[0.06em] text-sm'
                    : 'text-xs sm:text-sm'
                } ${
                  isSelected
                    ? 'bg-[#0EA5E9]/15 text-[#38BDF8]'
                    : 'text-[var(--text-primary)] hover:bg-white/[0.06]'
                }`}
              >
                <span className="truncate">{opt.label}</span>
                {isSelected && <Check className="w-3.5 h-3.5 text-[#38BDF8] shrink-0" />}
              </button>
            );
          })}
        </motion.div>
      )}
    </AnimatePresence>
  );

  return (
    <>
      <button
        ref={triggerRef}
        id={id}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={ariaLabel}
        onClick={toggleOpen}
        className={triggerClasses}
      >
        <span className="flex items-center gap-2 min-w-0 truncate">
          {leftIcon && <span className="shrink-0 text-[var(--text-muted)]">{leftIcon}</span>}
          <span className="truncate">{selectedOption?.label}</span>
        </span>
        <ChevronDown
          className={`w-3.5 h-3.5 shrink-0 transition-transform duration-200 ${
            isHero ? 'text-white/90' : 'text-[var(--text-secondary)]'
          } ${open ? 'rotate-180' : ''}`}
          strokeWidth={1.75}
        />
      </button>

      {typeof document !== 'undefined' ? createPortal(menu, document.body) : null}
    </>
  );
}

export default CustomSelect;
