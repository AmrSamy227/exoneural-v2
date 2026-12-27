import React, { useRef } from 'react';
import {
  motion,
  useMotionValue,
  useSpring,
  useTransform,
  useMotionTemplate,
  useReducedMotion,
} from 'framer-motion';

interface TiltedCardProps {
  children: React.ReactNode;
  className?: string;
  fullHeight?: boolean;
  maxTilt?: number;
  spotlightColor?: string;
  as?: 'div' | 'section' | 'article' | 'button';
  onClick?: () => void;
  type?: 'button' | 'submit' | 'reset';
  'aria-label'?: string;
}

const SPRING_CONFIG = { stiffness: 260, damping: 24, mass: 0.6 };

export const TiltedCard: React.FC<TiltedCardProps> = ({
  children,
  className = '',
  fullHeight = false,
  maxTilt = 4,
  spotlightColor = 'rgba(56, 189, 248, 0.14)',
  as = 'div',
  onClick,
  type,
  'aria-label': ariaLabel,
}) => {
  const cardRef = useRef<HTMLDivElement>(null);
  const shouldReduceMotion = useReducedMotion();

  const mouseX = useMotionValue(0);
  const mouseY = useMotionValue(0);
  const normX = useMotionValue(0);
  const normY = useMotionValue(0);
  const hovered = useMotionValue(0);

  const rotateX = useSpring(
    useTransform(normY, [-0.5, 0.5], [maxTilt, -maxTilt]),
    SPRING_CONFIG
  );
  const rotateY = useSpring(
    useTransform(normX, [-0.5, 0.5], [-maxTilt, maxTilt]),
    SPRING_CONFIG
  );
  const scale = useSpring(useTransform(hovered, [0, 1], [1, 1.012]), SPRING_CONFIG);

  const spotlightBg = useMotionTemplate`radial-gradient(420px circle at ${mouseX}px ${mouseY}px, ${spotlightColor}, transparent 75%)`;

  const handleMouseMove = (e: React.MouseEvent<HTMLElement>) => {
    if (shouldReduceMotion || !cardRef.current) return;
    const rect = cardRef.current.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    mouseX.set(x);
    mouseY.set(y);
    normX.set(x / rect.width - 0.5);
    normY.set(y / rect.height - 0.5);
  };

  const handleMouseEnter = () => {
    if (!shouldReduceMotion) {
      hovered.set(1);
    }
  };

  const handleMouseLeave = () => {
    hovered.set(0);
    normX.set(0);
    normY.set(0);
  };

  const MotionTag = motion[as] as React.ElementType;

  return (
    <div style={{ perspective: 1100 }} className={fullHeight ? 'h-full' : undefined}>
      <MotionTag
        ref={cardRef}
        type={as === 'button' ? type || 'button' : undefined}
        onClick={onClick}
        aria-label={ariaLabel}
        onMouseMove={handleMouseMove}
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
        style={
          shouldReduceMotion
            ? undefined
            : {
                rotateX,
                rotateY,
                scale,
                transformStyle: 'preserve-3d',
              }
        }
        className={`relative overflow-hidden bg-gradient-to-b from-white/[0.04] to-white/[0.015] backdrop-blur-[6px] border border-white/15 hover:border-sky-400/40 rounded-xl hover:rounded-2xl transition-[border-color,border-radius,box-shadow] duration-300 shadow-[inset_0_1px_0_rgba(255,255,255,0.06)] hover:shadow-[0_16px_40px_rgba(2,8,20,0.55),inset_0_1px_0_rgba(125,211,252,0.16)] ${className}`}
      >
        {/* Top 1px specular highlight */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-6 top-0 h-px z-10 bg-gradient-to-r from-transparent via-sky-300/35 to-transparent"
        />
        {/* Cursor-following radial spotlight */}
        {!shouldReduceMotion && (
          <motion.div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 z-0 transition-opacity duration-300"
            style={{
              opacity: hovered,
              background: spotlightBg,
            }}
          />
        )}

        <div className="relative z-10 h-full flex flex-col">{children}</div>
      </MotionTag>
    </div>
  );
};

export default TiltedCard;
