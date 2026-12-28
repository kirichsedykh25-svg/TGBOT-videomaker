/**
 * Сцена: окно говорящего уезжает из полного кадра в карточку, под ним — фон.
 *
 * `<Stage plan={plan}>{слой камеры}</Stage>` оборачивает видео и больше ничего:
 * вставки, графика и субтитры стоят снаружи и со сценой не двигаются.
 *
 * Главное правило — ДЕРЕВО ОДНО НА ВСЕ КАДРЫ. Сцены нет — узлы те же, только
 * стили нейтральные: окно во весь кадр, без скругления, наклона, тени и
 * обрезки. Стоило бы обёртке появляться только на время сцены, React
 * пересоздавал бы `<Video>` на её границах, а пересозданное видео — это
 * повторное открытие файла и пустой кадр посреди ролика. Нейтральное состояние
 * проверено на кадрах вне сцен: они совпадают с кадрами боевой композиции
 * `Reel` пиксель в пиксель.
 *
 * Геометрию компонент не считает: `stageAt` (`motion.mjs`) — формулы контракта
 * из шапки `src/core/overlay_models.py`, по ним же Python знает, где окно в
 * каждом кадре, и пересчитывает трек лица. Отсюда единственное место во всём
 * слое графики, где движется не только `transform`: на входе и выходе сцены
 * окно меняет размер и скругление — контракт задаёт его прямоугольником, а
 * обрезку с постоянным радиусом углов масштабом не выразить. Это дюжина кадров
 * на сцену; в покое сцены не меняется ничего.
 *
 * Слои снизу вверх: фон сцены → корпус рамки (телефон, полароид) → окно с
 * видео → детали рамки поверх экрана. Окно режет видео по скруглённому
 * прямоугольнику (`overflow: hidden`), а само видео внутри него — блок W×H с
 * трансформом контракта. Второй копии видео нет: фон «размытый кадр» — заранее
 * приготовленная картинка, а не фильтр поверх ролика.
 */

import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import type { RenderPlan } from "../types";
import { activeScene, stageAt } from "./motion.mjs";
import { cutoutWindow } from "./Cutout";
import { Picture, assetUrl, assetsPrefix } from "./Overlays";
import { visualsOf, type PlanScene, type PlanSceneBg } from "./types";

const HEX = /^#[0-9a-f]{6}$/i;

/** Тот же цвет светлее: кромка корпуса телефона — не отдельное число плана. */
const lighten = (color: string, amount: number): string => {
  if (!HEX.test(color)) return color;
  const n = parseInt(color.slice(1), 16);
  const mix = (c: number) => Math.round(c + (255 - c) * amount);
  return `rgb(${mix(n >> 16)}, ${mix((n >> 8) & 255)}, ${mix(n & 255)})`;
};

// --------------------------------------------------------------------------- фон

/**
 * Лист в клетку — одними градиентами, без картинки: тонкая клетка, каждая
 * четвёртая линия толще (так разлинована настоящая миллиметровка), сверху
 * пятно света и лёгкое затемнение к краям. Ровная заливка с сеткой читается
 * как обои редактора, а не как бумага.
 */
const paperStyle = (bg: PlanSceneBg): React.CSSProperties => {
  const cell = bg.grid;
  const light =
    "radial-gradient(120% 80% at 22% 8%, rgba(255, 255, 255, 0.60), rgba(255, 255, 255, 0) 62%)";
  const shade =
    "radial-gradient(150% 115% at 50% 45%, rgba(70, 55, 30, 0) 60%, rgba(70, 55, 30, 0.16) 100%)";
  if (!(cell > 0)) {
    return { backgroundColor: bg.color, backgroundImage: `${light}, ${shade}` };
  }
  const thin = Math.max(1.5, cell / 30);
  const thick = thin * 1.9;
  const line = (deg: number, width: number) => {
    const edge = `${width.toFixed(2)}px`;
    return `linear-gradient(${deg}deg, ${bg.line_color} ${edge}, transparent ${edge})`;
  };
  const big = cell * 4;
  // Полклетки от края: линия по самой кромке кадра читается как рамка.
  const off = cell / 2;
  return {
    backgroundColor: bg.color,
    backgroundImage: [
      light,
      shade,
      line(180, thick),
      line(90, thick),
      line(180, thin),
      line(90, thin),
    ].join(", "),
    backgroundSize: [
      "100% 100%",
      "100% 100%",
      `${big}px ${big}px`,
      `${big}px ${big}px`,
      `${cell}px ${cell}px`,
      `${cell}px ${cell}px`,
    ].join(", "),
    backgroundPosition: ["0 0", "0 0", ...Array(4).fill(`${off}px ${off}px`)].join(", "),
  };
};

/** Свет сверху на тёмной доске: без него градиент выглядит плоской заливкой. */
const GLOW =
  "radial-gradient(110% 60% at 50% 0%, rgba(255, 255, 255, 0.09), rgba(255, 255, 255, 0) 70%)";

const backdropStyle = (bg: PlanSceneBg): React.CSSProperties => {
  if (bg.kind === "paper") return paperStyle(bg);
  if (bg.kind === "gradient") {
    return {
      backgroundColor: bg.color,
      backgroundImage: `${GLOW}, linear-gradient(180deg, ${bg.color}, ${bg.color2})`,
    };
  }
  // `board` и подложка под `still`: ровный цвет плана.
  return { backgroundColor: bg.color, backgroundImage: bg.kind === "board" ? GLOW : undefined };
};

/** Original abstract editorial motif, never a fake chart, UI counter or claim.
 * It lives in the measured board above the portrait, not over the speaker or
 * subtitles. Actual words and numeric facts are composed by Overlays from the
 * validated EDL; this adds only unlabelled SVG visual structure. */
const FocusBoard: React.FC<{ scene: PlanScene; accent: string }> = ({ scene, accent }) => {
  const {width: W, height: H} = useVideoConfig();
  const top = H * .054, left = W*.065, wide = W*.87;
  const tall = scene.window.y-top-H*.014;
  if (!scene.layout.startsWith("focus_") || tall <= 0 || !scene.heading) return null;
  const remaining = top+tall-(scene.heading.rect.y+scene.heading.rect.height)-H*.021;
  const motifH = Math.max(0, Math.min(H*.10, remaining));
  const motifW = Math.min(wide*.38, motifH*2.7);
  const stroke = accent || "#D4F76C";
  return <div style={{position:"absolute",left,top,width:wide,height:tall,borderRadius:W*.032,
    boxSizing:"border-box",border:`${Math.max(1,W*.002)}px solid rgba(220,241,247,.22)`,
    backgroundImage:"radial-gradient(ellipse at 20% 5%,rgba(204,244,126,.13),transparent 58%),linear-gradient(145deg,#172A38,#0C1722)",
    boxShadow:`0 ${H*.009}px ${H*.023}px #0005`,overflow:"hidden"}}>
      <div style={{position:"absolute",top:0,left:W*.032,width:wide*.22,height:Math.max(2,H*.003),background:stroke,borderBottomLeftRadius:3,borderBottomRightRadius:3}} />
      <div style={{position:"absolute",inset:0,opacity:.09,backgroundSize:`${W*.06}px ${W*.06}px`,backgroundImage:"linear-gradient(to right,#A2B5C3 1px,transparent 1px),linear-gradient(to bottom,#A2B5C3 1px,transparent 1px)"}} />
      {scene.items.length === 0 && motifH>=H*.035 ?
        <svg aria-hidden="true" viewBox="0 0 180 72" width={motifW} height={motifH} style={{position:"absolute",left:(wide-motifW)/2,bottom:H*.012}}>
          {scene.layout === "focus_turn" ? <g fill="none" stroke={stroke} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
            <rect x="12" y="14" width="64" height="42" rx="8" opacity=".55" fill="#234150"/><rect x="103" y="14" width="64" height="42" rx="8" fill="#233D35"/><path d="M59 35H119M109 26l10 9-10 9" strokeWidth="4"/><path d="M25 25h23m-23 10h14m80-10h28m-28 10h19" opacity=".55"/>
          </g> : scene.layout === "focus_example" ? <g fill="none" stroke={stroke} strokeWidth="3" strokeLinejoin="round">
            <rect x="40" y="5" width="74" height="46" rx="8" opacity=".42"/><rect x="62" y="21" width="78" height="46" rx="8" fill="#143441"/><path d="M81 44l9 9 23-22" strokeLinecap="round" strokeWidth="4"/>
          </g> : scene.layout === "focus_question" ? <g fill="none" stroke={stroke} strokeWidth="3" strokeLinecap="round">
            <circle cx="90" cy="36" r="29" fill="#233D35"/><path d="M76 26c0-15 28-15 28 0 0 10-14 9-14 20m0 9v1" strokeWidth="5"/>
          </g> : <g fill={stroke}><path d="M55 38H41c2-13 9-19 18-21v-8C39 12 27 26 27 47v12h28zM109 38H95c2-13 9-19 18-21v-8C93 12 81 26 81 47v12h28z" opacity=".76"/></g>}
        </svg> : null}
    </div>;
};

/**
 * Фон одной сцены. Узел есть всегда, виден — только пока идёт его сцена:
 * картинка `still` грузится один раз в начале рендера, а не на первом кадре
 * сцены, а спрятанный узел браузер не рисует.
 */
const Backdrop: React.FC<{ bg: PlanSceneBg; scene: PlanScene; shown: boolean; prefix: string; accent: string }> = React.memo(
  ({ bg, scene, shown, prefix, accent }) => (
    <div
      style={{
        position: "absolute",
        inset: 0,
        overflow: "hidden",
        visibility: shown ? "visible" : "hidden",
        ...backdropStyle(bg),
      }}
    >
      {/*
        Кадр приезжает уже размытым И затемнённым (`overlays._still`): второе
        затемнение здесь утопило бы его в чёрном. Цвет плана остаётся под
        картинкой — им закрыт фон, если файл не загрузился.
      */}
      {bg.kind === "still" && bg.asset ? (
        <Picture src={assetUrl(prefix, bg.asset)} fit="cover" />
      ) : null}
      {scene.layout.startsWith("focus_") && <FocusBoard scene={scene} accent={accent}/>}
    </div>
  ),
);

// --------------------------------------------------------------------------- рамка

/** Во сколько раз низ полароида толще остальных полей. */
const POLAROID_CHIN = 3.4;

/** Одна тень вниз: сдвиг, размытие (px) и плотность чёрного. */
const drop = (y: number, blur: number, alpha: number): string =>
  `0 ${y.toFixed(1)}px ${blur.toFixed(1)}px rgba(0, 0, 0, ${alpha.toFixed(3)})`;

/**
 * Тень окна без рамки: широкая мягкая, контактная и светлая кромка в волос.
 * Растёт вместе с ходом сцены — окно во весь кадр тени не отбрасывает.
 */
const windowShadow = (p: number, k: number): string | undefined =>
  p > 0
    ? [
        drop(34 * k * p, 84 * k * p, 0.34 * p),
        drop(8 * k * p, 20 * k * p, 0.24 * p),
        `0 0 0 ${(2 * k * p).toFixed(2)}px rgba(255, 255, 255, ${(0.14 * p).toFixed(3)})`,
      ].join(", ")
    : undefined;

export const Stage: React.FC<{ plan: RenderPlan; children: React.ReactNode }> = ({
  plan,
  children,
}) => {
  const frame = useCurrentFrame();
  const { fps, width: W, height: H } = useVideoConfig();
  const visuals = React.useMemo(() => visualsOf(plan), [plan.meta]);
  const scenes: PlanScene[] = visuals?.scenes ?? [];
  const prefix = assetsPrefix(plan);

  const index = activeScene(scenes, frame, fps);
  const scene = index >= 0 ? scenes[index] : null;
  const s = stageAt(scene, frame, fps, W, H);
  const p = s.p;
  // Размеры рамки и теней заданы в пикселях кадра 1920 и едут за его высотой.
  const k = H / 1920;

  const chrome = scene && p > 0 ? scene.chrome : "none";
  const bezel = scene && p > 0 ? p * scene.bezel : 0;
  const bezelColor = scene?.bezel_color || "#000000";
  const rim = chrome === "phone" ? 3 * k * p : 0;
  const rimColor = lighten(bezelColor, 0.16);
  const framed = chrome === "phone" || chrome === "polaroid";
  // Вырезанный спикер (`Cutout.tsx`): у окна нет кромки и тени прямоугольника —
  // края тают. Тени силуэта здесь нет: ей нужен CSS-фильтр, а он на программном
  // GL дороже всей сцены; быстрая сборка кладёт её сама (`fastrender._in_scene`).
  const cutout = Boolean(scene?.cutout) && p > 0;

  // Остров телефона — в долях ширины экрана, как у настоящего.
  const islandW = s.width * 0.27;
  const islandH = s.width * 0.078;
  const button = (side: "left" | "right", top: number, tall: number): React.CSSProperties => ({
    position: "absolute",
    [side]: -(bezel + rim + 5 * k),
    top: s.height * top,
    width: 7 * k,
    height: s.height * tall,
    borderRadius: 3 * k,
    backgroundColor: rimColor,
    opacity: chrome === "phone" ? p : 0,
  });

  return (
    <AbsoluteFill>
      {scenes.map((item, i) => (
        <Backdrop key={i} bg={item.bg} scene={item} shown={i === index && p > 0} prefix={prefix} accent={plan.preset.colors.accent}/>
      ))}

      {/* Каркас: окно со всей рамкой наклоняется как одно целое, вокруг центра окна. */}
      <div
        style={{
          position: "absolute",
          left: s.x,
          top: s.y,
          width: s.width,
          height: s.height,
          transform: s.tilt !== 0 ? `rotate(${s.tilt.toFixed(3)}deg)` : undefined,
        }}
      >
        {/* Кнопки корпуса — под ним: из-за кромки торчат только их края. */}
        <div style={button("right", 0.25, 0.085)} />
        <div style={button("left", 0.15, 0.032)} />
        <div style={button("left", 0.21, 0.058)} />
        <div style={button("left", 0.285, 0.058)} />

        {/*
          Корпус рамки лежит ПОД окном и шире его на толщину рамки. Кольцо
          поверх окна оставляло бы волосяную щель между своей внутренней
          кромкой и скруглением видео — сглаживание двух краёв не совпадает.
        */}
        <div
          style={{
            position: "absolute",
            left: -bezel,
            right: -bezel,
            top: -bezel,
            bottom: chrome === "polaroid" ? -bezel * POLAROID_CHIN : -bezel,
            borderRadius: s.radius + bezel,
            backgroundColor: bezelColor,
            opacity: framed ? Math.min(1, p * 3) : 0,
            // Телефон — тёмный предмет на тёмном фоне, его тень плотнее;
            // у белого полароида такая же читалась бы как грязь вокруг рамки.
            boxShadow: framed
              ? [
                  chrome === "phone" ? `0 0 0 ${rim.toFixed(2)}px ${rimColor}` : null,
                  drop(46 * k * p, 110 * k * p, chrome === "phone" ? 0.55 : 0.34),
                  drop(10 * k * p, 26 * k * p, chrome === "phone" ? 0.38 : 0.22),
                ]
                  .filter(Boolean)
                  .join(", ")
              : undefined,
          }}
        />

        {/*
          Окно: режет видео по скруглённому прямоугольнику. Без сцены резать
          нечего, и обрезка снята: с ней Chromium растеризует слой камеры
          через промежуточную поверхность, и кадр без единой сцены отличался
          бы от боевого на единицу яркости в нескольких процентах пикселей.
        */}
        <div
          style={{
            position: "absolute",
            inset: 0,
            overflow: p > 0 ? "hidden" : "visible",
            borderRadius: s.radius,
            boxShadow: framed || cutout ? undefined : windowShadow(p, k),
            ...(cutout && scene?.cutout?.feather !== false
              ? cutoutWindow(p, s.width, s.height)
              : null),
          }}
        >
          {/* Видео внутри окна: блок W×H от левого верхнего угла, трансформ контракта. */}
          <div
            style={{
              position: "absolute",
              left: 0,
              top: 0,
              width: W,
              height: H,
              transformOrigin: "0 0",
              transform:
                p > 0
                  ? `translate(${s.tx.toFixed(3)}px, ${s.ty.toFixed(3)}px) ` +
                    `scale(${s.scale.toFixed(5)})`
                  : undefined,
            }}
          >
            {children}
          </div>
        </div>

        {/* Остров телефона с глазком камеры — поверх экрана. */}
        <div
          style={{
            position: "absolute",
            left: (s.width - islandW) / 2,
            top: s.width * 0.03,
            width: islandW,
            height: islandH,
            borderRadius: islandH / 2,
            backgroundColor: "#000000",
            boxShadow: "inset 0 0 0 1.5px rgba(255, 255, 255, 0.07)",
            opacity: chrome === "phone" ? p : 0,
          }}
        >
          <div
            style={{
              position: "absolute",
              right: islandH * 0.3,
              top: islandH * 0.31,
              width: islandH * 0.38,
              height: islandH * 0.38,
              borderRadius: "50%",
              background: "radial-gradient(circle at 35% 35%, #2A3350, #0A0C14 70%)",
            }}
          />
        </div>
      </div>
    </AbsoluteFill>
  );
};
