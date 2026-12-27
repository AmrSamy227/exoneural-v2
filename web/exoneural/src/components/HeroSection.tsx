import React, { useState } from 'react';
import { motion } from 'framer-motion';
import CustomSelect from './ui/CustomSelect';

export type HeroModelOption = 'LightGBM' | 'XGBoost' | 'RandomForest' | 'Ensemble';
export type HeroPresetOption = 'confirmed' | 'candidate' | 'false_positive' | 'hot_jupiter';
export type HeroInputMode = 'manual' | 'csv';

interface HeroSectionProps {
  onLaunch: (config: {
    model: HeroModelOption;
    preset: HeroPresetOption;
    inputMode: HeroInputMode;
  }) => void;
}

const HeroSection: React.FC<HeroSectionProps> = ({ onLaunch }) => {
  const [model, setModel] = useState<HeroModelOption>('LightGBM');
  const [preset, setPreset] = useState<HeroPresetOption>('confirmed');
  const [inputMode, setInputMode] = useState<HeroInputMode>('manual');

  const handleLaunch = () => {
    onLaunch({ model, preset, inputMode });
    const target = document.getElementById('workbench');
    if (target) {
      target.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  };

  return (
    <section
      aria-label="ExoNeural Hero"
      className="relative w-full min-h-[92dvh] sm:min-h-[88dvh] flex flex-col justify-end bg-[#050810]"
    >
      {/* Supplied Hero Background Image — full-width fill on desktop, shifted slightly up */}
      <div
        aria-hidden="true"
        className="absolute inset-0 overflow-hidden"
      >
        <div
          className="w-full h-full bg-no-repeat bg-[length:175%_auto] bg-[position:50%_3.75rem] sm:bg-cover sm:bg-[position:50%_20%]"
          style={{
            backgroundImage: "url('/images/hero-bg.jpg')",
          }}
        />
        {/* Bottom & top atmospheric vignettes for seamless blending */}
        <div
          className="absolute inset-0"
          style={{
            background:
              'linear-gradient(180deg, rgba(5, 8, 16, 0.55) 0%, rgba(5, 8, 16, 0.04) 24%, rgba(5, 8, 16, 0.08) 65%, rgba(5, 8, 16, 0.94) 94%, #050810 100%)',
          }}
        />
      </div>

      {/* Bottom Architectural Command Bar — straddles the seam between Hero and next section */}
      <div className="relative z-20 w-full max-w-5xl mx-auto px-3 sm:px-6 translate-y-1/2">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
        >
          <div className="bg-[#060B16]/80 backdrop-blur-md border border-white/25 rounded-none overflow-hidden grid grid-cols-2 lg:grid-cols-5 shadow-2xl">
          {/* Column 1: Classifier Model */}
          <div className="px-3 py-2 sm:px-4 sm:py-3 border-b border-r lg:border-b-0 border-white/20 flex flex-col justify-center">
            <label
              htmlFor="hero-model"
              className="text-[9px] sm:text-[10px] font-mono uppercase tracking-[0.12em] sm:tracking-[0.14em] text-[#B8C4D8] mb-0.5 sm:mb-1"
            >
              Classifier Model
            </label>
            <CustomSelect
              id="hero-model"
              variant="hero"
              value={model}
              onChange={(v) => setModel(v as HeroModelOption)}
              options={[
                { value: 'LightGBM', label: 'LightGBM' },
                { value: 'XGBoost', label: 'XGBoost' },
                { value: 'RandomForest', label: 'RandomForest' },
                { value: 'Ensemble', label: 'Ensemble' },
              ]}
            />
          </div>

          {/* Column 2: Target Preset */}
          <div className="px-3 py-2 sm:px-4 sm:py-3 border-b lg:border-b-0 lg:border-r border-white/20 flex flex-col justify-center">
            <label
              htmlFor="hero-preset"
              className="text-[9px] sm:text-[10px] font-mono uppercase tracking-[0.12em] sm:tracking-[0.14em] text-[#B8C4D8] mb-0.5 sm:mb-1"
            >
              Target Preset
            </label>
            <CustomSelect
              id="hero-preset"
              variant="hero"
              value={preset}
              onChange={(v) => setPreset(v as HeroPresetOption)}
              options={[
                { value: 'confirmed', label: 'Confirmed KOI' },
                { value: 'candidate', label: 'Candidate World' },
                { value: 'false_positive', label: 'False Positive' },
                { value: 'hot_jupiter', label: 'Hot Jupiter' },
              ]}
            />
          </div>

          {/* Column 3: Input Mode */}
          <div className="px-3 py-2 sm:px-4 sm:py-3 border-b border-r lg:border-b-0 border-white/20 flex flex-col justify-center">
            <label
              htmlFor="hero-mode"
              className="text-[9px] sm:text-[10px] font-mono uppercase tracking-[0.12em] sm:tracking-[0.14em] text-[#B8C4D8] mb-0.5 sm:mb-1"
            >
              Input Mode
            </label>
            <CustomSelect
              id="hero-mode"
              variant="hero"
              value={inputMode}
              onChange={(v) => setInputMode(v as HeroInputMode)}
              options={[
                { value: 'manual', label: 'Manual · 25 Params' },
                { value: 'csv', label: 'CSV Batch Upload' },
              ]}
            />
          </div>

          {/* Column 4: Catalog */}
          <div className="px-3 py-2 sm:px-4 sm:py-3 border-b lg:border-b-0 lg:border-r border-white/20 flex flex-col justify-center">
            <span className="text-[9px] sm:text-[10px] font-mono uppercase tracking-[0.12em] sm:tracking-[0.14em] text-[#B8C4D8] mb-0.5 sm:mb-1">
              Archive
            </span>
            <span className="font-display text-xs sm:text-base uppercase tracking-[0.06em] font-semibold text-white">
              Kepler KOI
            </span>
          </div>

          {/* Column 5: Primary Action */}
          <button
            type="button"
            onClick={handleLaunch}
            className="col-span-2 lg:col-span-1 py-2.5 sm:py-3 px-4 bg-[#0099FF] hover:bg-[#0EA5E9] active:bg-[#0284C7] text-white font-display font-semibold tracking-[0.12em] uppercase text-xs sm:text-sm rounded-none transition-colors flex items-center justify-center"
          >
            Launch Classifier
          </button>
          </div>
        </motion.div>
      </div>
    </section>
  );
};

export default HeroSection;
