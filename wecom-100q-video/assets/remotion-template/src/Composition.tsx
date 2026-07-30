import {Audio, Video} from "@remotion/media";
import {z} from "zod";
import {
  AbsoluteFill,
  CalculateMetadataFunction,
  Composition,
  Easing,
  interpolate,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export const wecomSchema = z.object({
  title: z.string(),
  solution: z.string(),
  value: z.string(),
  videoSrc: z.string(),
  audioSrc: z.string(),
  backgroundType: z.enum(["person", "screen"]),
  durationSeconds: z.number().min(8).max(12),
  solutionAt: z.number().min(0),
  valueAt: z.number().min(0),
});

type Props = z.infer<typeof wecomSchema>;

const fontStack =
  '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';

const clamp = {
  extrapolateLeft: "clamp" as const,
  extrapolateRight: "clamp" as const,
};

const profiles = {
  person: {
    titleTop: 210,
    cardTop: 1020,
    cardWidth: 780,
    cardInitialHeight: 290,
    cardFullHeight: 370,
    cardPadding: 44,
    cardPaddingY: 42,
    cardBackground:
      "linear-gradient(135deg, rgba(27, 35, 42, 0.72), rgba(49, 58, 65, 0.66))",
    cardBlur: 14,
    bodySize: 54,
    longBodySize: 48,
    musicVolume: 0.9,
  },
  screen: {
    titleTop: 300,
    cardTop: 700,
    cardWidth: 800,
    cardInitialHeight: 310,
    cardFullHeight: 395,
    cardPadding: 40,
    cardPaddingY: 40,
    cardBackground:
      "linear-gradient(135deg, rgba(27, 35, 42, 0.58), rgba(49, 58, 65, 0.52))",
    cardBlur: 8,
    bodySize: 54,
    longBodySize: 52,
    musicVolume: 0.72,
  },
} as const;

const Title: React.FC<{text: string; top: number}> = ({text, top}) => {
  const frame = useCurrentFrame();

  return (
    <div
      style={{
        position: "absolute",
        left: 88,
        top,
        width: 904,
        display: "flex",
        alignItems: "stretch",
        gap: 28,
        opacity: interpolate(frame, [0, 10], [0.78, 1], {
          ...clamp,
          easing: Easing.bezier(0.16, 1, 0.3, 1),
        }),
        translate: `0 ${interpolate(frame, [0, 12], [10, 0], {
          ...clamp,
          easing: Easing.bezier(0.16, 1, 0.3, 1),
        })}px`,
      }}
    >
      <div
        style={{
          width: 13,
          minHeight: 116,
          borderRadius: 7,
          flexShrink: 0,
          backgroundColor: "#0082EF",
          scale: `1 ${interpolate(frame, [0, 12], [0.72, 1], {
            ...clamp,
            easing: Easing.bezier(0.16, 1, 0.3, 1),
          })}`,
          transformOrigin: "center top",
          boxShadow: "0 2px 10px rgba(0,0,0,0.22)",
        }}
      />
      <div
        style={{
          maxWidth: 850,
          color: "white",
          fontFamily: fontStack,
          fontWeight: 800,
          fontSize: 90,
          lineHeight: 1.18,
          letterSpacing: "-6px",
          textWrap: "balance",
          whiteSpace: "pre-line",
          textShadow:
            "0 3px 5px rgba(0,0,0,0.95), 0 8px 20px rgba(0,0,0,0.60)",
        }}
      >
        {text}
      </div>
    </div>
  );
};

const InformationPanel: React.FC<{
  solution: string;
  value: string;
  backgroundType: Props["backgroundType"];
  valueDelay: number;
}> = ({solution, value, backgroundType, valueDelay}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const profile = profiles[backgroundType];
  const valueStart = Math.round(valueDelay * fps);
  const longestText = Math.max(
    solution.replace(/\s/g, "").length,
    value.replace(/\s/g, "").length,
  );
  const solutionLines = solution.split("\n").length;
  const valueLines = value.split("\n").length;
  const hasOverlongBodyLine = [...solution.split("\n"), ...value.split("\n")].some(
    (line) => line.replace(/\s/g, "").length > 14,
  );
  if (hasOverlongBodyLine) {
    throw new Error(
      "正文单行超过 14 个字符，可能发生浏览器二次折行；请按语义手工换行。",
    );
  }
  const fitsAt = (size: number) => {
    const solutionHeight = solutionLines * size * 1.38;
    const valueHeight = valueLines * size * 1.35;
    const available =
      profile.cardFullHeight - profile.cardPaddingY * 2;
    return solutionHeight + valueHeight + 20 <= available;
  };
  const bodySize =
    longestText > 22 || !fitsAt(profile.bodySize)
      ? profile.longBodySize
      : profile.bodySize;

  if (!fitsAt(bodySize)) {
    throw new Error(
      "解决方案和业务价值触碰安全区：请减少显示换行或返回文案审核，不要单独缩小其中一段。",
    );
  }

  return (
    <div
      style={{
        position: "absolute",
        left: 80,
        top: profile.cardTop,
        width: profile.cardWidth,
        height: interpolate(
          frame,
          [0, valueStart - 4, valueStart + 12],
          [profile.cardInitialHeight, profile.cardInitialHeight, profile.cardFullHeight],
          clamp,
        ),
        boxSizing: "border-box",
        borderRadius: 30,
        padding: profile.cardPadding,
        overflow: "hidden",
        background: profile.cardBackground,
        backdropFilter: `blur(${profile.cardBlur}px)`,
        boxShadow:
          "0 16px 40px rgba(0,0,0,0.22), inset 0 0 0 1px rgba(255,255,255,0.18)",
        opacity: interpolate(frame, [0, 12], [0, 1], {
          ...clamp,
          easing: Easing.bezier(0.16, 1, 0.3, 1),
        }),
        translate: `0 ${interpolate(frame, [0, 14], [22, 0], {
          ...clamp,
          easing: Easing.bezier(0.16, 1, 0.3, 1),
        })}px`,
      }}
    >
      <div
        style={{
          position: "absolute",
          left: profile.cardPadding,
          right: profile.cardPadding,
          top: profile.cardPaddingY,
          color: "white",
          fontFamily: fontStack,
          fontWeight: 750,
          fontSize: bodySize,
          lineHeight: 1.38,
          letterSpacing: "-0.8px",
          whiteSpace: "pre-line",
          textShadow: "0 2px 5px rgba(0,0,0,0.72)",
        }}
      >
        {solution}
      </div>
      <div
        style={{
          position: "absolute",
          left: profile.cardPadding,
          right: profile.cardPadding,
          bottom: profile.cardPaddingY,
          color: "white",
          fontFamily: fontStack,
          fontWeight: 750,
          fontSize: bodySize,
          lineHeight: 1.35,
          letterSpacing: "-0.8px",
          whiteSpace: "pre-line",
          textShadow: "0 2px 5px rgba(0,0,0,0.72)",
          opacity: interpolate(frame, [valueStart, valueStart + 12], [0, 1], {
            ...clamp,
            easing: Easing.bezier(0.16, 1, 0.3, 1),
          }),
          translate: `0 ${interpolate(
            frame,
            [valueStart, valueStart + 14],
            [18, 0],
            {
              ...clamp,
              easing: Easing.bezier(0.16, 1, 0.3, 1),
            },
          )}px`,
        }}
      >
        {value}
      </div>
    </div>
  );
};

export const Wecom100Q: React.FC<Props> = ({
  title,
  solution,
  value,
  videoSrc,
  audioSrc,
  backgroundType,
  solutionAt,
  valueAt,
}) => {
  const {fps, durationInFrames} = useVideoConfig();
  const profile = profiles[backgroundType];
  const titleLines = title.split("\n");
  const titleLineLimit = backgroundType === "person" ? 2 : 3;
  if (
    titleLines.length > titleLineLimit ||
    titleLines.some((line) => line.replace(/\s/g, "").length > 10)
  ) {
    throw new Error(
      `标题需手工排成不超过 ${titleLineLimit} 行，且每行不超过 10 个字符；标题字号保持 90px。`,
    );
  }

  return (
    <AbsoluteFill style={{backgroundColor: "#111"}}>
      <Video
        src={staticFile(videoSrc)}
        muted
        objectFit="cover"
        style={{width: "100%", height: "100%"}}
      />
      {audioSrc ? (
        <Audio
          src={staticFile(audioSrc)}
          volume={(frame) =>
            interpolate(
              frame,
              [
                0,
                Math.round(0.25 * fps),
                durationInFrames - Math.round(0.55 * fps),
                durationInFrames,
              ],
              [0, profile.musicVolume, profile.musicVolume, 0],
              clamp,
            )
          }
        />
      ) : null}
      <Title text={title} top={profile.titleTop} />
      <Sequence from={Math.round(solutionAt * fps)} layout="none">
        <InformationPanel
          solution={solution}
          value={value}
          backgroundType={backgroundType}
          valueDelay={valueAt - solutionAt}
        />
      </Sequence>
    </AbsoluteFill>
  );
};

export const calculateWecomMetadata: CalculateMetadataFunction<Props> = ({
  props,
}) => {
  return {
    durationInFrames: Math.round(props.durationSeconds * 30),
  };
};

export const WecomComposition: React.FC = () => {
  return (
    <Composition
      id="Wecom100Q"
      component={Wecom100Q}
      durationInFrames={300}
      fps={30}
      width={1080}
      height={1920}
      schema={wecomSchema}
      calculateMetadata={calculateWecomMetadata}
      defaultProps={{
        title: "销售离职，客户\n怎么留在公司？",
        solution: "用企业微信离职继承，\n根据企业规则转给新负责人。",
        value: "客户不流失，服务不断档。",
        videoSrc: "background.mp4",
        audioSrc: "bgm.mp3",
        backgroundType: "person",
        durationSeconds: 10,
        solutionAt: 2,
        valueAt: 5.2,
      }}
    />
  );
};
