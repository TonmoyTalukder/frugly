---
name: design-styles
description: "Use when a screen must follow a visual style, or the user is choosing one: skeuomorphism, neumorphism, glassmorphism, claymorphism, brutalism, minimalism, maximalism, liquid glass, bento grid, spatial UI."
---
# Design styles

You know how these styles look. This skill says where each one fits, and what goes wrong with it.

## 1. Before you choose

- An existing product has a style. Keep it, unless the user asks for a new one.
- The style is for the surface. It never decides the order of the content, the words or how a control works.
- Use one style. Take at most one idea from a second one.
- When the user has not chosen, offer two that fit the people and the task, with one reason each.

## 2. The styles

| Style | Fits | Poor choice for | Goes wrong when |
|---|---|---|---|
| Skeuomorphism | Audio, instruments, games, one known object | Data tables, long forms | Texture sits behind text; decoration looks like a button |
| Neumorphism | A few large controls: a player, a thermostat | Forms, dense screens, bright surroundings | Fields, buttons and switches are only a soft shadow and cannot be seen |
| Glassmorphism | Panels over a picture or a gradient | Long text, tables, slow devices | Text is measured on the panel colour, not on what shines through |
| Claymorphism | Children, learning, playful products | Banking, medical, expert tools | All blocks look pressable; pale switches vanish on pale cards |
| Brutalism | Portfolios, events, editorial, strong brands | Sensitive or stressful tasks | Everything shouts, and the main action is lost |
| Minimalism | Tools, reading, forms | A first visit that needs guidance | Pale grey switches, borders and hints; icons without words |
| Maximalism | Campaigns, music, fashion | Daily work, dense data | Patterns run behind text; there is no quiet place |
| Liquid glass | Bars and controls that float over content | The content itself, glass on glass | A control loses contrast when the content under it scrolls |
| Bento grid | Overviews, features, dashboards | Steps with an order, long text | Tiles have empty halves; the reading order differs from the source |
| Spatial UI | Headsets, 3D scenes, large displays | Ordinary forms on a phone | Depth carries meaning alone; targets are small |

On Apple, Android and similar platforms, use the material that the system offers instead of copying it.

## 3. What every style must pass

- Text has a contrast of 4.5 to 1, large text 3 to 1, against the worst place behind it.
- The edge or the fill of every field, button and switch has 3 to 1 against its surroundings: **also a
  switch that is off**. A soft shadow does not count. Add a thin darker line; the style survives it.
- On, off, selected, disabled, error and keyboard focus each look different, and not by colour alone.
- Motion stops for people who ask for less motion. A see-through surface becomes solid for people who ask
  for less transparency or more contrast, and where blur is not available.
- Blur is expensive: a few surfaces, never each row of a list.
- It works at 320 pixels wide, and with text at 200 percent.

## 4. Prove it

Take a screenshot at phone and laptop width when you can, and look at it. Calculate the contrast of an
off switch, a field edge and the smallest text from their real colours. Say what you could not check.
