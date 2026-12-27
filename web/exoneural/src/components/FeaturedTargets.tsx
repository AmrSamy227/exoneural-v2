import React from 'react';
import { motion } from 'framer-motion';
import TiltedCard from './ui/TiltedCard';

export interface FeaturedTargetItem {
  name: string;
  subtitle: string;
  distance: string;
  orbitalPeriod: string;
  transitDepth: string;
  presetKey: 'confirmed' | 'candidate' | 'hot_jupiter';
  image: string;
}

interface FeaturedTargetsProps {
  onSelectTarget: (preset: 'confirmed' | 'candidate' | 'hot_jupiter') => void;
}

const FEATURED_TARGETS: FeaturedTargetItem[] = [
  {
    name: 'Kepler-452b',
    subtitle: 'Earth-like / Rocky candidate',
    distance: '1,402 ly',
    orbitalPeriod: '385 days',
    transitDepth: '0.10%',
    presetKey: 'confirmed',
    image: '/images/planet-kepler-452b.jpg',
  },
  {
    name: 'Kepler-22b',
    subtitle: 'Ocean World candidate',
    distance: '635 ly',
    orbitalPeriod: '290 days',
    transitDepth: '0.15%',
    presetKey: 'candidate',
    image: '/images/planet-kepler-22b.jpg',
  },
  {
    name: 'Kepler-186f',
    subtitle: 'Red dwarf habitable zone',
    distance: '582 ly',
    orbitalPeriod: '130 days',
    transitDepth: '0.08%',
    presetKey: 'hot_jupiter',
    image: '/images/planet-kepler-186f.jpg',
  },
];

const FeaturedTargets: React.FC<FeaturedTargetsProps> = ({ onSelectTarget }) => {
  const handleSelect = (presetKey: 'confirmed' | 'candidate' | 'hot_jupiter') => {
    onSelectTarget(presetKey);
    const workbench = document.getElementById('workbench');
    if (workbench) {
      workbench.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  return (
    <section aria-label="Featured Kepler targets" className="mt-16 mb-12">
      <div className="text-center max-w-2xl mx-auto mb-10">
        <p className="text-[11px] font-mono uppercase tracking-[0.22em] text-[var(--text-muted)] mb-2">
          Journeys Beyond · Kepler Objects of Interest
        </p>
        <h2 className="font-display text-3xl sm:text-4xl font-semibold uppercase tracking-[0.04em] text-[var(--text-primary)]">
          Featured Targets &amp; Candidates
        </h2>
        <p className="text-sm text-[var(--text-secondary)] mt-2">
          Representative Kepler systems illustrating the range of planetary radii, orbital periods, and transit depths.
        </p>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-3 gap-3 sm:gap-6">
        {FEATURED_TARGETS.map((target, index) => (
          <motion.div
            key={target.name}
            initial={{ opacity: 0, y: 12 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.2 }}
            transition={{ duration: 0.35, delay: index * 0.06, ease: [0.22, 1, 0.36, 1] }}
            className={index === FEATURED_TARGETS.length - 1 ? 'col-span-2 md:col-span-1' : ''}
          >
            <TiltedCard
              as="button"
              onClick={() => handleSelect(target.presetKey)}
              maxTilt={6}
              className="w-full text-left group focus-visible:outline-none"
            >
              {/* Planetary visual viewport */}
              <div className="relative h-28 sm:h-48 overflow-hidden border-b border-white/10">
                <img
                  src={target.image}
                  alt={target.name}
                  loading="lazy"
                  className="w-full h-full object-cover object-center transition-transform duration-500 ease-instrument group-hover:scale-105"
                />
                <div
                  aria-hidden="true"
                  className="absolute inset-0 bg-gradient-to-t from-[#050810]/70 via-transparent to-transparent"
                />
              </div>

              {/* Target telemetry */}
              <div className="p-3 sm:p-5 space-y-2.5 sm:space-y-4">
                <div>
                  <h3 className="text-sm sm:text-base font-medium text-[var(--text-primary)] group-hover:text-[var(--accent-hover)] transition-colors">
                    {target.name}
                  </h3>
                  <p className="text-[11px] sm:text-xs text-[var(--text-muted)] mt-0.5 line-clamp-1">
                    {target.subtitle}
                  </p>
                </div>

                <div className="space-y-1.5 sm:space-y-2 pt-2 border-t border-white/10 text-[11px] sm:text-xs font-mono tabular-nums">
                  <div className="flex justify-between gap-1">
                    <span className="text-[var(--text-muted)]">Distance</span>
                    <span className="text-[var(--text-primary)]">{target.distance}</span>
                  </div>
                  <div className="flex justify-between gap-1">
                    <span className="text-[var(--text-muted)]">Period</span>
                    <span className="text-[var(--text-primary)]">{target.orbitalPeriod}</span>
                  </div>
                  <div className="flex justify-between gap-1">
                    <span className="text-[var(--text-muted)]">Depth</span>
                    <span className="text-[var(--text-primary)]">{target.transitDepth}</span>
                  </div>
                </div>
              </div>
            </TiltedCard>
          </motion.div>
        ))}
      </div>
    </section>
  );
};

export default FeaturedTargets;
