#pragma once

#include "Engine/GameViewportClient.h"
#include "ConstructionSiteViewportClient.generated.h"

UCLASS()
class UConstructionSiteViewportClient : public UGameViewportClient
{
    GENERATED_BODY()

public:
    void Tick(float DeltaTime) override;
    void PostRender(UCanvas* Canvas) override;
    bool InputKey(const FInputKeyEventArgs& EventArgs) override;
    void LostFocus(FViewport* Viewport) override;

private:
    APlayerController* GetCameraController() const;
    bool PlaceCameraBesideDrone();
    void SetCameraLook(bool bEnable, bool bFocusViewport = true);

    TWeakObjectPtr<AActor> ViewedRobot;
    TWeakObjectPtr<APlayerController> InputController;
    bool bInitialDebugCameraSet = false;
    bool bLookingAround = false;
};
