export interface SampleOption {
  id: string;
  label: string;
  tag: string;
  url: string;
  description: string;
}

export const SOURCE_SAMPLES: SampleOption[] = [
  {
    id: "anim_hero_strut",
    label: "CyberRunner · Hero Strut",
    tag: "T-Pose · Mixamo",
    url: "/samples/anim_hero_strut.glb",
    description: "1.75m T-pose runner walk with hip bob, arm swing, and spine counter-twist.",
  },
  {
    id: "anim_combat_ready",
    label: "CyberRunner · Combat Weave",
    tag: "T-Pose · Spine Twist",
    url: "/samples/anim_combat_ready.glb",
    description: "Dynamic martial guard with torso yaw, knee crouch, and guard punches.",
  },
  {
    id: "anim_wave_victory",
    label: "CyberRunner · Wave & Hop",
    tag: "T-Pose · Wrist Roll",
    url: "/samples/anim_wave_victory.glb",
    description: "Overhead greeting wave exercising shoulder elevation and wrist pronation.",
  },
];

export const TARGET_SAMPLES: SampleOption[] = [
  {
    id: "char_mech_chibi",
    label: "MechChibi · 45° A-Pose",
    tag: "0.56× Legs · Rigify",
    url: "/samples/char_mech_chibi.glb",
    description: "Stout stylized mech in 45° A-pose with 2-spine chain and 0.56× leg ratio.",
  },
  {
    id: "char_unnamed_zup",
    label: "Z-Up Dummy · Unnamed Bones",
    tag: "Bone.001 · Twist · No Clavicle",
    url: "/samples/char_unnamed_zup.glb",
    description: "Zero bone names (Bone.001..020), Z-up Armature, 1 spine, and inline forearm twist.",
  },
  {
    id: "char_sentinel_001",
    label: "Sentinel · 0.01 Scale · -Z",
    tag: "0.01× Armature · VRM",
    url: "/samples/char_sentinel_001.glb",
    description: "Tall VRM sentinel exported facing -Z inside a 0.01 Armature wrapper.",
  },
  {
    id: "char_arachnid_bot",
    label: "Arachnid Drone · 6-Legged",
    tag: "Confidence Gate Demo",
    url: "/samples/char_arachnid_bot.glb",
    description: "Non-humanoid 6-legged drone demonstrating honest confidence gate + manual override.",
  },
];

export const DEFAULT_PREBAKED_RESULT_URL = "/samples/default_snapped.glb";
