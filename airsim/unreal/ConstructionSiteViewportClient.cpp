#include "ConstructionSiteViewportClient.h"

#include "CanvasItem.h"
#include "Engine/Canvas.h"
#include "Engine/Console.h"
#include "Engine/DebugCameraController.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpectatorPawn.h"
#include "InputCoreTypes.h"
#include "UnrealClient.h"
#include "Widgets/SViewport.h"

APlayerController* UConstructionSiteViewportClient::GetCameraController() const
{
    UGameInstance* Instance = GetWorld() ? GetWorld()->GetGameInstance() : nullptr;
    return Instance ? Instance->GetFirstLocalPlayerController() : nullptr;
}

void UConstructionSiteViewportClient::Tick(float DeltaTime)
{
    Super::Tick(DeltaTime);

    APlayerController* Controller = GetCameraController();
    if (!Controller || !GetWorld()->IsGameWorld())
    {
        return;
    }

    if (InputController.Get() != Controller)
    {
        SetCameraLook(false);
    }

    if (!ViewedRobot.IsValid())
    {
        bInitialDebugCameraSet = false;
        AActor* ViewTarget = Controller->GetViewTarget();
        if (ViewTarget && ViewTarget->GetClass()->GetFName() == FName(TEXT("UnrealRobot")))
        {
            ViewedRobot = ViewTarget;
        }
    }

    if (ViewedRobot.IsValid() && !bInitialDebugCameraSet)
    {
        bInitialDebugCameraSet = PlaceCameraBesideDrone();
    }
}

bool UConstructionSiteViewportClient::PlaceCameraBesideDrone()
{
    APlayerController* Controller = GetCameraController();
    if (!Controller || !ViewedRobot.IsValid())
    {
        return false;
    }

    if (!Controller->IsA<ADebugCameraController>())
    {
        Controller->ConsoleCommand(TEXT("ToggleDebugCamera"));
    }
    ADebugCameraController* Camera = Cast<ADebugCameraController>(GetCameraController());
    APawn* Spectator = Camera ? Camera->GetSpectatorPawn() : nullptr;
    if (!Spectator)
    {
        return false;
    }

    const FVector Target = ViewedRobot->GetActorLocation();
    const FVector Location = Target + FVector(-260.0, 160.0, 97.0);
    const FRotator Rotation = (Target - Location).Rotation();
    Spectator->SetActorLocationAndRotation(Location, Rotation, false, nullptr, ETeleportType::TeleportPhysics);
    Camera->SetControlRotation(Rotation);
    Camera->SetPawnMovementSpeedScale(0.2f);
    Camera->SetDisplay(false);
    SetCameraLook(false);
    return true;
}

void UConstructionSiteViewportClient::SetCameraLook(bool bEnable, bool bFocusViewport)
{
    bLookingAround = bEnable;
    APlayerController* Controller = GetCameraController();
    InputController = Controller;
    if (!Controller)
    {
        return;
    }

    Controller->SetShowMouseCursor(!bEnable);
    Controller->ResetIgnoreLookInput();
    Controller->SetIgnoreLookInput(!bEnable);
    Controller->ResetIgnoreMoveInput();

    if (!bEnable)
    {
        FInputModeGameAndUI Mode;
        if (bFocusViewport)
        {
            Mode.SetWidgetToFocus(GetGameViewportWidget());
        }
        Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
        Mode.SetHideCursorDuringCapture(false);
        Controller->SetInputMode(Mode);

        // Slate forwards the first right press and captures only for that drag.
        SetMouseCaptureMode(EMouseCaptureMode::CaptureDuringRightMouseDown);
    }
}

bool UConstructionSiteViewportClient::InputKey(const FInputKeyEventArgs& EventArgs)
{
    if (ViewportConsole && ViewportConsole->ConsoleActive())
    {
        return Super::InputKey(EventArgs);
    }

    const bool bPressed = EventArgs.Event == IE_Pressed;
    if (bPressed && EventArgs.Key == EKeys::Escape)
    {
        SetCameraLook(false);
        return true;
    }

    if (bPressed && (EventArgs.Key == EKeys::MouseScrollUp || EventArgs.Key == EKeys::MouseScrollDown))
    {
        if (ADebugCameraController* Camera = Cast<ADebugCameraController>(GetCameraController()))
        {
            if (EventArgs.Key == EKeys::MouseScrollUp)
            {
                Camera->IncreaseCameraSpeed();
            }
            else
            {
                Camera->DecreaseCameraSpeed();
            }
            return true;
        }
    }

    if (EventArgs.Key == EKeys::RightMouseButton)
    {
        if (bPressed && Cast<ADebugCameraController>(GetCameraController()))
        {
            SetCameraLook(true);
            return true;
        }
        if (EventArgs.Event == IE_Released && bLookingAround)
        {
            SetCameraLook(false);
            return true;
        }
    }

    return Super::InputKey(EventArgs);
}

void UConstructionSiteViewportClient::LostFocus(FViewport* Viewport)
{
    Super::LostFocus(Viewport);
    if (bLookingAround)
    {
        SetCameraLook(false, false);
    }
}

void UConstructionSiteViewportClient::PostRender(UCanvas* Canvas)
{
    Super::PostRender(Canvas);

    if (Canvas && GEngine && bInitialDebugCameraSet)
    {
        const FText Hint = NSLOCTEXT("RavenCamera", "ControlHint",
            "Right mouse drag: look   |   WASD: move   |   Scroll: speed   |   Esc: release mouse");
        FCanvasTextItem Text(FVector2D(20, 18), Hint, GEngine->GetSmallFont(), FLinearColor::White);
        Text.EnableShadow(FLinearColor::Black);
        Canvas->DrawItem(Text);
    }
}
