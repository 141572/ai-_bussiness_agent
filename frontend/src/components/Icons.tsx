import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement> & { size?: number };

export function OrchestrixLogo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      {/* Interlocking offset geometric blocks matching Orchestrix mark */}
      <path
        d="M11 4.5C11 3.67 11.67 3 12.5 3H21.5C22.33 3 23 3.67 23 4.5V13.5C23 14.33 22.33 15 21.5 15H19V18.5C19 19.33 18.33 20 17.5 20H15V26.5C15 27.33 14.33 28 13.5 28H5.5C4.67 28 4 27.33 4 26.5V17.5C4 16.67 4.67 16 5.5 16H8V11.5C8 10.67 8.67 10 9.5 10H11V4.5Z"
        fill="#141519"
      />
      <rect x="17" y="17" width="11" height="11" rx="2.4" fill="#141519" opacity="0.18" />
    </svg>
  );
}

export function IconTimelineBars({ size = 18, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <rect x="3" y="4.5" width="9" height="2.4" rx="1.2" fill="currentColor" />
      <rect x="7.5" y="8.8" width="9.5" height="2.4" rx="1.2" fill="currentColor" />
      <rect x="4.5" y="13.1" width="8" height="2.4" rx="1.2" fill="currentColor" />
    </svg>
  );
}

export function IconDiamondGrid({ size = 18, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <rect x="10" y="2.3" width="4.6" height="4.6" rx="1" transform="rotate(45 10 2.3)" stroke="currentColor" strokeWidth="1.5" />
      <rect x="14.5" y="6.8" width="4.6" height="4.6" rx="1" transform="rotate(45 14.5 6.8)" stroke="currentColor" strokeWidth="1.5" />
      <rect x="5.5" y="6.8" width="4.6" height="4.6" rx="1" transform="rotate(45 5.5 6.8)" stroke="currentColor" strokeWidth="1.5" />
      <rect x="10" y="11.3" width="4.6" height="4.6" rx="1" transform="rotate(45 10 11.3)" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

export function IconHubTree({ size = 18, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path
        d="M10 3V17M10 6L6 3.8M10 6L14 3.8M10 10.5L5.2 8.5M10 10.5L14.8 8.5M10 14L6 16.5M10 14L14 16.5"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function IconAiKnot({ size = 18, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <circle cx="10" cy="10" r="6.5" stroke="currentColor" strokeWidth="1.4" strokeDasharray="3 1.5" />
      <circle cx="10" cy="10" r="3.2" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10 3.5C12.5 3.5 14.5 6 14.5 10C14.5 14 12.5 16.5 10 16.5" stroke="currentColor" strokeWidth="1.4" />
    </svg>
  );
}

export function IconSparkAsterisk({ size = 18, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path
        d="M10 3V17M3 10H17M5.05 5.05L14.95 14.95M14.95 5.05L5.05 14.95"
        stroke="currentColor"
        strokeWidth="1.55"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function IconBell({ size = 17, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path
        d="M10 3.2C7.35 3.2 5.2 5.35 5.2 8V11.3L3.8 13.4C3.5 13.85 3.82 14.45 4.36 14.45H15.64C16.18 14.45 16.5 13.85 16.2 13.4L14.8 11.3V8C14.8 5.35 12.65 3.2 10 3.2Z"
        stroke="currentColor"
        strokeWidth="1.5"
      />
      <path d="M8.2 15.2C8.5 16.1 9.18 16.7 10 16.7C10.82 16.7 11.5 16.1 11.8 15.2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function IconCalendar({ size = 15, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <rect x="3.2" y="4.5" width="13.6" height="12.3" rx="2.5" stroke="currentColor" strokeWidth="1.5" />
      <path d="M3.5 8.2H16.5M7 2.8V5.4M13 2.8V5.4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function IconEye({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path
        d="M2.4 10C3.9 6.7 6.7 5 10 5C13.3 5 16.1 6.7 17.6 10C16.1 13.3 13.3 15 10 15C6.7 15 3.9 13.3 2.4 10Z"
        stroke="currentColor"
        strokeWidth="1.5"
      />
      <circle cx="10" cy="10" r="2.3" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

export function IconAgentBot({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <rect x="3.5" y="5.5" width="13" height="10.5" rx="3" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10 3V5.5M7.5 10.2H7.51M12.5 10.2H12.51M7.5 13H12.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

export function IconTasks({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <rect x="4" y="3.2" width="12" height="13.6" rx="2.3" stroke="currentColor" strokeWidth="1.5" />
      <path d="M7 7.5H13M7 10.5H13M7 13.5H10.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function IconDatabase({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <ellipse cx="10" cy="5.2" rx="5.8" ry="2.3" stroke="currentColor" strokeWidth="1.5" />
      <path d="M4.2 5.2V10C4.2 11.27 6.8 12.3 10 12.3C13.2 12.3 15.8 11.27 15.8 10V5.2" stroke="currentColor" strokeWidth="1.5" />
      <path d="M4.2 10V14.8C4.2 16.07 6.8 17.1 10 17.1C13.2 17.1 15.8 16.07 15.8 14.8V10" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

export function IconLogs({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <rect x="3.5" y="3.5" width="13" height="13" rx="2.5" stroke="currentColor" strokeWidth="1.5" />
      <path d="M6.5 8L8.5 10L6.5 12M10.5 12H13.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconBook({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path
        d="M10 5.2C8.6 4.2 6.4 3.9 3.5 4.3V15.2C6.4 14.8 8.6 15.1 10 16.1M10 5.2C11.4 4.2 13.6 3.9 16.5 4.3V15.2C13.6 14.8 11.4 15.1 10 16.1M10 5.2V16.1"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function IconFolder({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path
        d="M3.2 6.2C3.2 5.1 4.1 4.2 5.2 4.2H8.1L9.7 6H14.8C15.9 6 16.8 6.9 16.8 8V14.2C16.8 15.3 15.9 16.2 14.8 16.2H5.2C4.1 16.2 3.2 15.3 3.2 14.2V6.2Z"
        stroke="currentColor"
        strokeWidth="1.5"
      />
    </svg>
  );
}

export function IconBolt({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path
        d="M11 2.8L4.8 11H10L9 17.2L15.2 9H10L11 2.8Z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function IconWorkflow({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <rect x="3.2" y="3.2" width="5.6" height="5.6" rx="1.5" stroke="currentColor" strokeWidth="1.5" />
      <rect x="11.2" y="11.2" width="5.6" height="5.6" rx="1.5" stroke="currentColor" strokeWidth="1.5" />
      <path d="M8.8 6H12.5C13.33 6 14 6.67 14 7.5V11.2" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function IconHistory({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path d="M3.6 10A6.4 6.4 0 1 0 5.5 5.4L3.6 7.2M3.6 3.8V7.2H7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M10 6.6V10.2L12.4 11.6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function IconTemplate({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <rect x="3.5" y="3.2" width="13" height="13.6" rx="2.2" stroke="currentColor" strokeWidth="1.5" />
      <path d="M3.5 7.5H16.5M8.2 7.5V16.8" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

export function IconUsers({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <circle cx="8" cy="7.2" r="2.6" stroke="currentColor" strokeWidth="1.5" />
      <path d="M3.4 15.6C3.9 13.3 5.7 12 8 12C10.3 12 12.1 13.3 12.6 15.6" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      <circle cx="13.6" cy="7.8" r="2" stroke="currentColor" strokeWidth="1.4" />
      <path d="M14.2 12.2C15.7 12.6 16.7 13.7 17 15.4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

export function IconSettings({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <circle cx="10" cy="10" r="2.4" stroke="currentColor" strokeWidth="1.5" />
      <path
        d="M10 3.2V4.8M10 15.2V16.8M3.2 10H4.8M15.2 10H16.8M5.2 5.2L6.3 6.3M13.7 13.7L14.8 14.8M14.8 5.2L13.7 6.3M6.3 13.7L5.2 14.8"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function IconLogout({ size = 16, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path d="M11.5 16.2H5.5C4.56 16.2 3.8 15.44 3.8 14.5V5.5C3.8 4.56 4.56 3.8 5.5 3.8H11.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      <path d="M8.5 10H16.4M16.4 10L13.7 7.3M16.4 10L13.7 12.7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconCube({ size = 15, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path
        d="M10 2.8L16.2 6.3V13.7L10 17.2L3.8 13.7V6.3L10 2.8Z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path d="M3.9 6.4L10 10L16.1 6.4M10 10V17.1" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

export function IconSparkEdit({ size = 15, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path d="M4 15.8L7.6 15L15.4 7.2C16 6.6 16 5.6 15.4 5L15 4.6C14.4 4 13.4 4 12.8 4.6L5 12.4L4 15.8Z" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <path d="M6.5 4.2V6.4M5.4 5.3H7.6" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

export function IconShieldCheck({ size = 15, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path
        d="M10 2.8L15.8 5V9.8C15.8 13.3 13.4 16.1 10 17.3C6.6 16.1 4.2 13.3 4.2 9.8V5L10 2.8Z"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path d="M7.6 10.1L9.2 11.7L12.6 8.3" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconSparkles({ size = 15, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path
        d="M10.5 3.2L11.8 7.2L15.8 8.5L11.8 9.8L10.5 13.8L9.2 9.8L5.2 8.5L9.2 7.2L10.5 3.2Z"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      <path d="M15.2 13.5V16.5M13.7 15H16.7" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

export function IconClock({ size = 15, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <circle cx="10" cy="10" r="6.8" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10 6.4V10.2L12.6 11.7" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function IconDotsVertical({ size = 15, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <circle cx="10" cy="5" r="1.25" fill="currentColor" />
      <circle cx="10" cy="10" r="1.25" fill="currentColor" />
      <circle cx="10" cy="15" r="1.25" fill="currentColor" />
    </svg>
  );
}

export function IconLayers({ size = 15, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path d="M10 3.8L16.4 7.3L10 10.8L3.6 7.3L10 3.8Z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
      <path d="M3.6 10.4L10 13.9L16.4 10.4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M3.6 13.3L10 16.8L16.4 13.3" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconNodeLink({ size = 15, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <circle cx="6.2" cy="6.2" r="2.2" stroke="currentColor" strokeWidth="1.4" />
      <circle cx="13.8" cy="13.8" r="2.2" stroke="currentColor" strokeWidth="1.4" />
      <path d="M7.9 7.9L12.1 12.1" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

export function IconExpand({ size = 15, ...p }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" fill="none" {...p}>
      <path d="M12.2 4.2H15.8V7.8M15.6 4.4L11.4 8.6M7.8 15.8H4.2V12.2M4.4 15.6L8.6 11.4" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

/** 3D Glossy Dark Folder with tilted paper sheets matching Shared Files card */
export function SharedFilesIllustration() {
  return (
    <svg width="160" height="118" viewBox="0 0 160 118" fill="none" className="shared-folder-svg" aria-hidden="true">
      <defs>
        <radialGradient id="warmHalo" cx="50%" cy="62%" r="52%">
          <stop offset="0%" stopColor="#f59e56" stopOpacity="0.30" />
          <stop offset="65%" stopColor="#f8c79c" stopOpacity="0.10" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="folderBack" x1="30" y1="22" x2="130" y2="105" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#26272c" />
          <stop offset="100%" stopColor="#121316" />
        </linearGradient>
        <linearGradient id="folderFront" x1="28" y1="45" x2="132" y2="106" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#3c3e45" stopOpacity="0.82" />
          <stop offset="45%" stopColor="#222328" stopOpacity="0.90" />
          <stop offset="100%" stopColor="#131417" stopOpacity="0.96" />
        </linearGradient>
        <linearGradient id="folderRim" x1="28" y1="46" x2="132" y2="105" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.45" />
          <stop offset="50%" stopColor="#ffffff" stopOpacity="0.12" />
          <stop offset="100%" stopColor="#ffffff" stopOpacity="0.22" />
        </linearGradient>
      </defs>

      {/* Ambient warm glow */}
      <ellipse cx="80" cy="76" rx="72" ry="36" fill="url(#warmHalo)" />
      <ellipse cx="80" cy="105" rx="46" ry="6" fill="#141519" fillOpacity="0.14" />

      {/* Folder back plate */}
      <path
        d="M33 28C33 23.58 36.58 20 41 20H65.5C67.9 20 70.18 21.08 71.7 22.94L75.8 28H119C123.42 28 127 31.58 127 36V94C127 98.42 123.42 102 119 102H41C36.58 102 33 98.42 33 94V28Z"
        fill="url(#folderBack)"
      />

      {/* Left tilted white sheet */}
      <g transform="rotate(-9 64 56)">
        <rect x="44" y="28" width="46" height="56" rx="5" fill="#eceef2" stroke="#ffffff" strokeWidth="1" />
        <rect x="51" y="37" width="22" height="2.6" rx="1.3" fill="#c5c9d3" />
        <rect x="51" y="43" width="30" height="2.4" rx="1.2" fill="#d5d8e0" />
        <rect x="51" y="49" width="26" height="2.4" rx="1.2" fill="#d5d8e0" />
      </g>

      {/* Right tilted white sheet */}
      <g transform="rotate(7 94 56)">
        <rect x="68" y="26" width="48" height="58" rx="5" fill="#f9fafb" stroke="#e5e7ec" strokeWidth="1" />
        <rect x="76" y="35" width="20" height="2.6" rx="1.3" fill="#bfc4cf" />
        <rect x="76" y="41" width="31" height="2.4" rx="1.2" fill="#d3d7df" />
        <rect x="76" y="47" width="27" height="2.4" rx="1.2" fill="#d3d7df" />
        <rect x="76" y="53" width="23" height="2.4" rx="1.2" fill="#e1e4ea" />
      </g>

      {/* Translucent glass front pocket */}
      <path
        d="M31 52C31 48.13 34.13 45 38 45H122C125.87 45 129 48.13 129 52L126.2 95.5C125.95 99.16 122.91 102 119.24 102H40.76C37.09 102 34.05 99.16 33.8 95.5L31 52Z"
        fill="url(#folderFront)"
        stroke="url(#folderRim)"
        strokeWidth="1.2"
      />
      {/* Top glossy specular highlight */}
      <path d="M38 46.2H122" stroke="#ffffff" strokeOpacity="0.38" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}
