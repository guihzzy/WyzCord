#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod installer;

use eframe::egui::{self, Color32, FontId, Margin, RichText, Rounding, Stroke, Vec2};
use installer::{Branch, BranchInfo, WorkerEvent};
use std::sync::mpsc::{self, Receiver};

// WyzCord minimalist obsidian + Wyz pink palette
const BG: Color32 = Color32::from_rgb(9, 7, 12);
const SURFACE: Color32 = Color32::from_rgb(17, 13, 22);
const SURFACE_HOVER: Color32 = Color32::from_rgb(25, 19, 32);
const SURFACE_ACTIVE: Color32 = Color32::from_rgb(31, 17, 34);
const BORDER: Color32 = Color32::from_rgb(36, 28, 46);
const PINK: Color32 = Color32::from_rgb(232, 29, 98);
const PINK_HOVER: Color32 = Color32::from_rgb(250, 52, 118);
const PINK_SOFT: Color32 = Color32::from_rgba_premultiplied(232, 29, 98, 32);
const TEXT: Color32 = Color32::from_rgb(244, 242, 247);
const MUTED: Color32 = Color32::from_rgb(142, 133, 158);
const GREEN: Color32 = Color32::from_rgb(44, 230, 160);
const AMBER: Color32 = Color32::from_rgb(245, 166, 35);
const RED: Color32 = Color32::from_rgb(242, 63, 86);

const WYZINHO_PNG: &[u8] = include_bytes!("../assets/wyzinho.png");

struct WyzInstallerApp {
    branches: Vec<BranchInfo>,
    selected: Branch,
    busy: bool,
    status: String,
    status_is_error: bool,
    logs: Vec<String>,
    show_logs: bool,
    rx: Option<Receiver<WorkerEvent>>,
    logo: Option<egui::TextureHandle>,
}

impl WyzInstallerApp {
    fn new(cc: &eframe::CreationContext<'_>) -> Self {
        let mut visuals = egui::Visuals::dark();
        visuals.panel_fill = BG;
        visuals.window_fill = BG;
        visuals.extreme_bg_color = SURFACE;
        visuals.widgets.noninteractive.bg_fill = SURFACE;
        visuals.widgets.noninteractive.fg_stroke = Stroke::new(1.0_f32, TEXT);
        visuals.widgets.inactive.bg_fill = SURFACE;
        visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, BORDER);
        visuals.widgets.hovered.bg_fill = SURFACE_HOVER;
        visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, PINK);
        visuals.widgets.active.bg_fill = SURFACE_ACTIVE;
        visuals.widgets.active.bg_stroke = Stroke::new(1.0_f32, PINK);
        visuals.selection.bg_fill = PINK_SOFT;
        visuals.selection.stroke = Stroke::new(1.0_f32, PINK);
        cc.egui_ctx.set_visuals(visuals);

        let logo = load_logo_texture(&cc.egui_ctx);
        let branches = installer::scan_branches();
        let selected = branches
            .iter()
            .find(|b| b.injected)
            .or_else(|| branches.iter().find(|b| b.phoenix_version.is_some()))
            .or_else(|| branches.iter().find(|b| b.installed))
            .map(|b| b.branch)
            .unwrap_or(Branch::Dev);

        Self {
            branches,
            selected,
            busy: false,
            status: "Selecione um canal do Discord.".into(),
            status_is_error: false,
            logs: Vec::new(),
            show_logs: false,
            rx: None,
            logo,
        }
    }

    fn refresh(&mut self) {
        self.branches = installer::scan_branches();
    }

    fn selected_info(&self) -> &BranchInfo {
        self.branches
            .iter()
            .find(|b| b.branch == self.selected)
            .unwrap_or(&self.branches[0])
    }

    fn start_task<F: FnOnce(mpsc::Sender<WorkerEvent>)>(&mut self, f: F) {
        let (tx, rx) = mpsc::channel();
        self.rx = Some(rx);
        self.busy = true;
        self.status_is_error = false;
        f(tx);
    }

    fn poll_worker(&mut self, ctx: &egui::Context) {
        let mut finished = None;
        if let Some(rx) = &self.rx {
            while let Ok(ev) = rx.try_recv() {
                match ev {
                    WorkerEvent::Status(s) => self.status = s,
                    WorkerEvent::Log(l) => self.logs.push(l),
                    WorkerEvent::Done(res) => finished = Some(res),
                }
            }
        }
        if let Some(res) = finished {
            self.busy = false;
            self.rx = None;
            match res {
                Ok(msg) => {
                    self.status = msg;
                    self.status_is_error = false;
                }
                Err(err) => {
                    self.status = err.clone();
                    self.logs.push(format!("ERRO: {err}"));
                    self.status_is_error = true;
                }
            }
            self.refresh();
        }
        if self.busy {
            ctx.request_repaint_after(std::time::Duration::from_millis(80));
        }
    }
}

fn load_logo_texture(ctx: &egui::Context) -> Option<egui::TextureHandle> {
    let img = image::load_from_memory(WYZINHO_PNG).ok()?.to_rgba8();
    let size = [img.width() as usize, img.height() as usize];
    let color_img = egui::ColorImage::from_rgba_unmultiplied(size, img.as_raw());
    Some(ctx.load_texture("wyzinho", color_img, egui::TextureOptions::LINEAR))
}

fn load_window_icon() -> Option<egui::IconData> {
    let img = image::load_from_memory(WYZINHO_PNG).ok()?.to_rgba8();
    Some(egui::IconData {
        rgba: img.as_raw().clone(),
        width: img.width(),
        height: img.height(),
    })
}

impl eframe::App for WyzInstallerApp {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.poll_worker(ctx);

        let panel_frame = egui::Frame::none()
            .fill(BG)
            .inner_margin(Margin::symmetric(22.0, 20.0));

        egui::CentralPanel::default().frame(panel_frame).show(ctx, |ui| {
            // Header
            ui.horizontal(|ui| {
                if let Some(tex) = &self.logo {
                    ui.add(egui::Image::new(tex).fit_to_exact_size(Vec2::splat(38.0)));
                    ui.add_space(6.0);
                }
                ui.vertical(|ui| {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("Wyz").font(FontId::proportional(20.0)).strong().color(PINK));
                        ui.add_space(-6.0);
                        ui.label(RichText::new("Cord").font(FontId::proportional(20.0)).strong().color(TEXT));
                        ui.add_space(4.0);
                        ui.label(RichText::new("v0.2.8").font(FontId::proportional(11.5)).color(MUTED));
                    });
                    ui.label(
                        RichText::new("Instalador nativo para Discord Phoenix")
                            .font(FontId::proportional(12.0))
                            .color(MUTED),
                    );
                });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    let refresh_btn = egui::Button::new(
                        RichText::new("Atualizar").font(FontId::proportional(12.0)).color(MUTED),
                    )
                    .fill(SURFACE)
                    .stroke(Stroke::new(1.0, BORDER))
                    .rounding(Rounding::same(6.0));
                    if ui.add_enabled(!self.busy, refresh_btn).clicked() {
                        self.refresh();
                        self.status = "Lista atualizada.".into();
                        self.status_is_error = false;
                    }
                });
            });

            ui.add_space(16.0);
            let rect = ui.available_rect_before_wrap();
            ui.painter().line_segment(
                [rect.left_top(), egui::pos2(rect.right(), rect.top())],
                Stroke::new(1.0, BORDER),
            );
            ui.add_space(16.0);

            ui.label(
                RichText::new("CANAIS DO DISCORD")
                    .font(FontId::proportional(10.5))
                    .strong()
                    .color(MUTED),
            );
            ui.add_space(8.0);

            // 4 branch rows
            let branches_snapshot = self.branches.clone();
            for info in &branches_snapshot {
                let is_sel = self.selected == info.branch;
                let fill = if is_sel { SURFACE_ACTIVE } else { SURFACE };
                let stroke = if is_sel {
                    Stroke::new(1.2, PINK)
                } else {
                    Stroke::new(1.0, BORDER)
                };

                let row_frame = egui::Frame::none()
                    .fill(fill)
                    .stroke(stroke)
                    .rounding(Rounding::same(8.0))
                    .inner_margin(Margin::symmetric(14.0, 11.0));

                let resp = row_frame
                    .show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        ui.horizontal(|ui| {
                            // Selection dot
                            let (dot_rect, _) =
                                ui.allocate_exact_size(Vec2::splat(14.0), egui::Sense::hover());
                            let center = dot_rect.center();
                            ui.painter().circle_stroke(
                                center,
                                6.0,
                                Stroke::new(1.5, if is_sel { PINK } else { MUTED }),
                            );
                            if is_sel {
                                ui.painter().circle_filled(center, 3.2, PINK);
                            }

                            ui.add_space(6.0);
                            ui.vertical(|ui| {
                                ui.horizontal(|ui| {
                                    ui.label(
                                        RichText::new(info.branch.label())
                                            .font(FontId::proportional(14.0))
                                            .strong()
                                            .color(if info.installed { TEXT } else { MUTED }),
                                    );
                                    ui.label(
                                        RichText::new(info.branch.short_tag())
                                            .font(FontId::proportional(9.5))
                                            .color(if is_sel { PINK } else { MUTED }),
                                    );
                                });
                                let sub = match (&info.phoenix_version, info.installed) {
                                    (Some(v), _) => format!("Phoenix {v}"),
                                    (None, true) => "Apenas Electron (sem Phoenix)".into(),
                                    (None, false) => "Não instalado neste PC".into(),
                                };
                                ui.label(RichText::new(sub).font(FontId::proportional(11.5)).color(MUTED));
                            });

                            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                let (badge_txt, badge_col) = if info.injected {
                                    ("Injetado", GREEN)
                                } else if info.phoenix_version.is_some() {
                                    ("Pronto", TEXT)
                                } else if info.installed {
                                    ("Sem Phoenix", AMBER)
                                } else {
                                    ("Ausente", MUTED)
                                };
                                ui.label(
                                    RichText::new(badge_txt)
                                        .font(FontId::proportional(11.5))
                                        .strong()
                                        .color(badge_col),
                                );
                            });
                        });
                    })
                    .response
                    .interact(egui::Sense::click());

                if resp.clicked() && !self.busy {
                    self.selected = info.branch;
                }
                ui.add_space(7.0);
            }

            ui.add_space(10.0);

            // Actions
            let info = self.selected_info().clone();
            let needs_phoenix = info.installed && info.phoenix_version.is_none();

            let primary_label = if self.busy {
                "Processando...".to_string()
            } else if needs_phoenix {
                format!("Baixar Phoenix ({})", info.branch.short_tag())
            } else if info.injected {
                format!("Reinstalar no {}", info.branch.label())
            } else {
                format!("Instalar no {}", info.branch.label())
            };

            let can_primary = !self.busy
                && ((needs_phoenix && info.has_bootstrap) || info.phoenix_version.is_some());

            let primary_btn = egui::Button::new(
                RichText::new(primary_label)
                    .font(FontId::proportional(14.0))
                    .strong()
                    .color(Color32::WHITE),
            )
            .min_size(Vec2::new(ui.available_width(), 40.0))
            .fill(if can_primary { PINK } else { Color32::from_rgb(60, 28, 42) })
            .stroke(Stroke::NONE)
            .rounding(Rounding::same(8.0));

            if ui
                .add_enabled(can_primary, primary_btn)
                .on_hover_cursor(egui::CursorIcon::PointingHand)
                .clicked()
            {
                let b = info.branch;
                if needs_phoenix {
                    self.start_task(|tx| installer::download_phoenix(b, tx));
                } else {
                    self.start_task(|tx| installer::install_branch(b, tx));
                }
            }

            ui.add_space(8.0);

            let half_w = (ui.available_width() - 8.0) / 2.0;
            ui.horizontal(|ui| {
                let open_btn = egui::Button::new(
                    RichText::new("Abrir Discord")
                        .font(FontId::proportional(13.0))
                        .color(TEXT),
                )
                .min_size(Vec2::new(half_w, 34.0))
                .fill(SURFACE)
                .stroke(Stroke::new(1.0, BORDER))
                .rounding(Rounding::same(7.0));

                if ui
                    .add_enabled(!self.busy && info.phoenix_version.is_some(), open_btn)
                    .clicked()
                {
                    match installer::launch_discord(info.branch) {
                        Ok(()) => {
                            self.status = format!("Abrindo {} com WyzCord...", info.branch.label());
                            self.status_is_error = false;
                        }
                        Err(e) => {
                            self.status = e;
                            self.status_is_error = true;
                        }
                    }
                }

                let uninst_btn = egui::Button::new(
                    RichText::new("Desinstalar")
                        .font(FontId::proportional(13.0))
                        .color(if info.injected { PINK_HOVER } else { MUTED }),
                )
                .min_size(Vec2::new(half_w, 34.0))
                .fill(SURFACE)
                .stroke(Stroke::new(1.0, BORDER))
                .rounding(Rounding::same(7.0));

                if ui
                    .add_enabled(!self.busy && info.injected, uninst_btn)
                    .clicked()
                {
                    let b = info.branch;
                    self.start_task(|tx| installer::uninstall_branch(b, tx));
                }
            });

            ui.add_space(14.0);

            // Minimal status line + log toggle
            ui.horizontal(|ui| {
                if self.busy {
                    ui.add(egui::Spinner::new().size(13.0).color(PINK));
                }
                let col = if self.status_is_error { RED } else { MUTED };
                ui.label(RichText::new(&self.status).font(FontId::proportional(12.0)).color(col));
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    let toggle_lbl = if self.show_logs { "Ocultar log" } else { "Log" };
                    if ui
                        .add(
                            egui::Button::new(
                                RichText::new(toggle_lbl)
                                    .font(FontId::proportional(11.0))
                                    .color(MUTED),
                            )
                            .frame(false),
                        )
                        .clicked()
                    {
                        self.show_logs = !self.show_logs;
                    }
                });
            });

            if self.show_logs {
                ui.add_space(6.0);
                egui::Frame::none()
                    .fill(SURFACE)
                    .stroke(Stroke::new(1.0, BORDER))
                    .rounding(Rounding::same(6.0))
                    .inner_margin(Margin::same(8.0))
                    .show(ui, |ui| {
                        egui::ScrollArea::vertical()
                            .max_height(90.0)
                            .stick_to_bottom(true)
                            .show(ui, |ui| {
                                ui.set_width(ui.available_width());
                                if self.logs.is_empty() {
                                    ui.label(
                                        RichText::new("Sem eventos ainda.")
                                            .font(FontId::monospace(10.5))
                                            .color(MUTED),
                                    );
                                } else {
                                    for line in &self.logs {
                                        ui.label(
                                            RichText::new(line)
                                                .font(FontId::monospace(10.5))
                                                .color(MUTED),
                                        );
                                    }
                                }
                            });
                    });
            }
        });
    }
}

fn main() -> eframe::Result<()> {
    let mut viewport = egui::ViewportBuilder::default()
        .with_inner_size([460.0, 505.0])
        .with_min_inner_size([440.0, 480.0])
        .with_resizable(true)
        .with_title("WyzCord Installer");

    if let Some(icon) = load_window_icon() {
        viewport = viewport.with_icon(icon);
    }

    let options = eframe::NativeOptions {
        viewport,
        ..Default::default()
    };

    eframe::run_native(
        "WyzCord Installer",
        options,
        Box::new(|cc| Ok(Box::new(WyzInstallerApp::new(cc)))),
    )
}
